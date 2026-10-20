import uuid

from app.datasets.models import Dataset
from app.pipeline import stages
from app.runs import executor
from app.runs.models import AnalysisRun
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
