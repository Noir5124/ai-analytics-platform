import uuid

from app.datasets.models import Dataset
from app.pipeline import stages
from app.runs import executor
from app.runs.models import AnalysisRun, RunResult
from tests.runs.helpers import df_stage, make_dataset


def _make_run(db, ds_id, status="queued"):
    ds = db.get(Dataset, uuid.UUID(ds_id))
    run = AnalysisRun(owner_id=ds.owner_id, dataset_id=ds.id, features=["data_quality"], status=status)
    db.add(run)
    db.commit()
    return run


def test_startup_marks_interrupted_runs_failed(client, tmp_data_dir, db, run_session_factory):
    _, ds = make_dataset(client)
    queued, running, done = _make_run(db, ds), _make_run(db, ds, "running"), _make_run(db, ds, "done")
    assert executor.recover_interrupted_runs(run_session_factory) == 2
    for r in (queued, running, done):
        db.refresh(r)
    assert (queued.status, queued.error) == ("failed", "interrupted by restart")
    assert (running.status, running.error) == ("failed", "interrupted by restart")
    assert done.status == "done" and done.error is None


def test_worker_tolerates_deleted_dataset(client, tmp_data_dir, db, run_session_factory, monkeypatch):
    h, ds = make_dataset(client)
    monkeypatch.setattr(stages, "PIPELINE", [("c1", df_stage, "C1")])
    run_id = _make_run(db, ds).id
    assert client.delete(f"/api/datasets/{ds}", headers=h).status_code == 204
    executor.execute_run(run_id, run_session_factory)  # returns quietly
    assert list(tmp_data_dir.rglob("*.bin")) == []


def test_worker_cleans_file_when_dataset_deleted_mid_flight(
    client, tmp_data_dir, db, run_session_factory, monkeypatch
):
    h, ds = make_dataset(client)
    run_id = _make_run(db, ds).id

    def delete_dataset_stage(df, ctx):
        client.delete(f"/api/datasets/{ds}", headers=h)
        return stages.StageResult(payload={}, df=df)

    monkeypatch.setattr(stages, "PIPELINE", [("c1", delete_dataset_stage, "C1")])
    executor.execute_run(run_id, run_session_factory)
    assert list(tmp_data_dir.rglob("*.bin")) == []


def test_unreadable_file_fails_run(client, tmp_data_dir, db, run_session_factory):
    _, ds = make_dataset(client)
    run = _make_run(db, ds)
    for f in tmp_data_dir.rglob("*.bin"):
        f.unlink()
    executor.execute_run(run.id, run_session_factory)
    db.refresh(run)
    assert run.status == "failed" and run.error


def _run_status(db, run):
    db.refresh(run)
    return run.status, run.error


def test_non_serialisable_payload_is_that_stages_failure(client, tmp_data_dir, db, run_session_factory, monkeypatch):
    import numpy as np

    _, ds = make_dataset(client)
    run = _make_run(db, ds)
    bad = lambda df, ctx: stages.StageResult(payload={"n": np.int64(3)})  # noqa: E731
    ok = lambda df, ctx: stages.StageResult(payload={"n": 1})  # noqa: E731
    monkeypatch.setattr(stages, "PIPELINE", [("bad", bad, "Bad"), ("ok", ok, "Ok")])
    executor.execute_run(run.id, run_session_factory)
    db.refresh(run)
    assert run.status == "partial" and list(run.stage_errors) == ["bad"]


def test_stages_cannot_mutate_the_raw_frame(client, tmp_data_dir, db, run_session_factory, monkeypatch):
    _, ds = make_dataset(client)
    run = _make_run(db, ds)
    seen = {}

    def mutate(df, ctx):
        df.iloc[:, 0] = "changed"
        return stages.StageResult(payload={})

    def check(df, ctx):
        seen["unchanged"] = not (ctx.raw_df.iloc[:, 0] == "changed").all()
        return stages.StageResult(payload={})

    monkeypatch.setattr(stages, "PIPELINE", [("m", mutate, "M"), ("c", check, "C")])
    executor.execute_run(run.id, run_session_factory)
    assert seen == {"unchanged": True}


def test_storage_error_fails_run_not_stuck_running(client, tmp_data_dir, db, run_session_factory, monkeypatch):
    _, ds = make_dataset(client)
    run = _make_run(db, ds)
    monkeypatch.setattr(stages, "PIPELINE", [("c1", df_stage, "C1")])

    def boom(*a, **k):
        raise OSError("disk full")

    monkeypatch.setattr(executor, "store_encrypted", boom)
    executor.execute_run(run.id, run_session_factory)
    status, error = _run_status(db, run)
    assert status == "failed" and error and "disk" not in error


def test_integrity_error_with_run_present_fails_run(client, tmp_data_dir, db, run_session_factory, monkeypatch):
    from sqlalchemy.exc import IntegrityError

    _, ds = make_dataset(client)
    run = _make_run(db, ds)
    monkeypatch.setattr(stages, "PIPELINE", [("c1", df_stage, "C1")])

    def boom(*a, **k):
        raise IntegrityError("stmt", {}, Exception("x"))

    monkeypatch.setattr(executor, "store_encrypted", boom)
    executor.execute_run(run.id, run_session_factory)
    assert _run_status(db, run)[0] == "failed"


def test_nan_payload_is_that_stages_failure(client, tmp_data_dir, db, run_session_factory, monkeypatch):
    _, ds = make_dataset(client)
    run = _make_run(db, ds)
    bad = lambda df, ctx: stages.StageResult(payload={"n": float("nan")})  # noqa: E731
    monkeypatch.setattr(stages, "PIPELINE", [("bad", bad, "Bad")])
    executor.execute_run(run.id, run_session_factory)
    db.refresh(run)
    assert run.status == "partial" and list(run.stage_errors) == ["bad"]


def test_cleaning_impute_counts_reach_later_stages(client, tmp_data_dir, db, run_session_factory, monkeypatch):
    from app.pipeline.clean import cleaning_stage

    _, ds = make_dataset(client)
    run = _make_run(db, ds)
    seen = {}

    def spy(df, ctx):
        seen.update(ctx.impute_counts)
        return stages.StageResult(payload={})

    monkeypatch.setattr(stages, "PIPELINE", [("cleaning", cleaning_stage, "Cleaning", None), ("spy", spy, "Spy", None)])
    executor.execute_run(run.id, run_session_factory)
    db.refresh(run)
    assert run.status == "done"
    assert all(isinstance(k, str) and isinstance(v, int) and v > 0 for k, v in seen.items())
    from app.runs.models import RunResult
    actions = db.query(RunResult).filter_by(run_id=run.id, module="cleaning").one().payload["actions"]
    assert seen == {a["column"]: a["rows_affected"] for a in actions if a["action"].startswith("impute_")}


def test_model_storage_failure_fails_only_the_prediction_stage(client, tmp_data_dir, db, run_session_factory, monkeypatch):
    from app.models.records import TrainedModel

    _, ds = make_dataset(client)
    run = _make_run(db, ds)
    model_stage = lambda df, ctx: stages.StageResult(  # noqa: E731
        payload={"ok": 1, "model_record": {"kind": "supervised", "target": "t", "algorithm": "a", "metrics": {},
                                           "feature_schema": {}}}, artifacts={"model": b"bytes"})
    after = lambda df, ctx: stages.StageResult(payload={"n": 1})  # noqa: E731
    monkeypatch.setattr(stages, "PIPELINE", [("first", df_stage, "F"), ("prediction", model_stage, "P"), ("after", after, "A")])

    def boom(*a, **k):
        raise OSError("disk full")

    real = executor.store_encrypted
    monkeypatch.setattr(executor, "store_encrypted", lambda owner, data: boom() if data == b"bytes" else real(owner, data))
    executor.execute_run(run.id, run_session_factory)
    db.refresh(run)
    assert run.status == "partial" and list(run.stage_errors) == ["prediction"]
    assert "disk" not in run.stage_errors["prediction"]
    assert db.query(TrainedModel).filter_by(run_id=run.id).count() == 0
    modules = {r.module for r in db.query(RunResult).filter_by(run_id=run.id)}
    assert modules == {"first", "after"}
