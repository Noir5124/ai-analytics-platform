import uuid

import pytest

from app.datasets.models import Dataset
from app.pipeline import stages
from app.runs.models import AnalysisRun
from tests.datasets.test_datasets_api import auth_headers
from tests.runs.helpers import boom_stage, df_stage, make_dataset, ok_stage


@pytest.fixture
def setup(client, tmp_data_dir, inline_runs):
    return make_dataset(client)


def _run(client, h, ds, features=("data_quality",)):
    return client.post("/api/runs", json={"dataset_id": ds, "features": list(features)}, headers=h)


def test_create_run_executes_pipeline_inline(client, setup, monkeypatch):
    h, ds = setup
    monkeypatch.setattr(stages, "PIPELINE", [("quality", ok_stage("q"), "Data quality")])
    r = _run(client, h, ds)
    assert r.status_code == 201
    run = client.get(f"/api/runs/{r.json()['id']}", headers=h).json()
    assert run["status"] == "done" and run["progress"] == 100
    assert run["stages"] == [{"module": "quality", "label": "Data quality", "status": "done"}]
    assert run["features"] == ["data_quality"] and run["stage_errors"] == {} and run["error"] is None
    res = client.get(f"/api/runs/{run['id']}/results", headers=h).json()
    assert res["quality"]["stage"] == "q"


def test_failing_stage_makes_run_partial(client, setup, monkeypatch):
    h, ds = setup
    monkeypatch.setattr(
        stages,
        "PIPELINE",
        [("a", ok_stage("a"), "A"), ("boom", boom_stage, "Boom"), ("c", ok_stage("c"), "C")],
    )
    rid = _run(client, h, ds).json()["id"]
    run = client.get(f"/api/runs/{rid}", headers=h).json()
    assert run["status"] == "partial" and run["progress"] == 100
    assert list(run["stage_errors"]) == ["boom"]
    assert run["stage_errors"]["boom"].startswith("ValueError")
    assert "secret" not in run["stage_errors"]["boom"]
    assert [s["status"] for s in run["stages"]] == ["done", "failed", "done"]
    assert set(client.get(f"/api/runs/{rid}/results", headers=h).json()) == {"a", "c"}


def test_stage_chaining_and_cleaned_file(client, setup, monkeypatch, tmp_data_dir, db):
    h, ds = setup
    seen = {}

    def second(df, ctx):
        seen["flag"] = "cleaned_flag" in df.columns
        seen["warn"] = dict(ctx.warnings_from)
        return stages.StageResult(payload={})

    monkeypatch.setattr(stages, "PIPELINE", [("c1", df_stage, "C1"), ("c2", second, "C2")])
    rid = _run(client, h, ds).json()["id"]
    assert seen == {"flag": True, "warn": {}}
    run = db.get(AnalysisRun, uuid.UUID(rid))
    assert run.cleaned_path and (tmp_data_dir / run.cleaned_path).exists()
    assert len(list(tmp_data_dir.rglob("*.bin"))) == 2


def test_failed_stage_falls_back_to_raw_frame_and_warns(client, setup, monkeypatch):
    h, ds = setup
    seen = {}

    def after(df, ctx):
        seen["cols"] = "cleaned_flag" in df.columns
        seen["warn"] = list(ctx.warnings_from)
        return stages.StageResult(payload={})

    monkeypatch.setattr(stages, "PIPELINE", [("cleaning", boom_stage, "Cleaning"), ("quality", after, "Q")])
    _run(client, h, ds)
    assert seen == {"cols": False, "warn": ["cleaning"]}


def test_unavailable_feature_rejected(client, setup):
    h, ds = setup
    r = _run(client, h, ds, ["prediction", "nope"])
    assert r.status_code == 400 and r.json()["code"] == "feature_unavailable"
    assert r.json()["details"]["features"] == ["nope", "prediction"]  # sorted


def test_no_features_rejected(client, setup):
    h, ds = setup
    r = _run(client, h, ds, [])
    assert r.status_code == 400 and r.json()["code"] == "no_features"


def test_runs_owner_scoped(client, setup, monkeypatch):
    h, ds = setup
    monkeypatch.setattr(stages, "PIPELINE", [])
    rid = _run(client, h, ds).json()["id"]
    other = auth_headers(client, "b@x.com")
    assert client.get(f"/api/runs/{rid}", headers=other).status_code == 404
    assert client.get(f"/api/runs/{rid}/results", headers=other).status_code == 404
    assert client.get("/api/runs/not-a-uuid", headers=other).status_code == 404
    assert client.get("/api/runs", headers=other).json() == []
    assert _run(client, other, ds).status_code == 404
    assert client.get(f"/api/datasets/{ds}/features", headers=other).status_code == 404


def test_results_409_while_running(client, setup, db):
    h, ds = setup
    dsr = db.get(Dataset, uuid.UUID(ds))
    run = AnalysisRun(owner_id=dsr.owner_id, dataset_id=dsr.id, features=["data_quality"], status="running")
    db.add(run)
    db.commit()
    r = client.get(f"/api/runs/{run.id}/results", headers=h)
    assert r.status_code == 409 and r.json()["code"] == "run_not_finished"


def test_list_runs_newest_first_with_dataset_name(client, setup, monkeypatch):
    h, ds = setup
    monkeypatch.setattr(stages, "PIPELINE", [])
    first = _run(client, h, ds).json()["id"]
    second = _run(client, h, ds).json()["id"]
    items = client.get("/api/runs", headers=h).json()
    assert [i["id"] for i in items] == [second, first]
    assert items[0]["dataset_name"] == "sales_retail.csv" and items[0]["niches"] == ["sales_retail"]
    assert len(client.get("/api/runs?limit=1", headers=h).json()) == 1
    assert client.get("/api/runs?limit=51", headers=h).status_code == 422


def test_features_endpoint(client, setup):
    h, ds = setup
    out = client.get(f"/api/datasets/{ds}/features", headers=h).json()
    assert len(out) == 10 and out[0]["id"] == "data_quality" and out[0]["supported"]


def test_dataset_delete_removes_run_files(client, setup, monkeypatch, tmp_data_dir):
    h, ds = setup
    monkeypatch.setattr(stages, "PIPELINE", [("c1", df_stage, "C1")])
    _run(client, h, ds)
    assert len(list(tmp_data_dir.rglob("*.bin"))) == 2
    assert client.delete(f"/api/datasets/{ds}", headers=h).status_code == 204
    assert list(tmp_data_dir.rglob("*.bin")) == []
    assert client.get("/api/runs", headers=h).json() == []


def test_delete_all_removes_run_files(client, setup, monkeypatch, tmp_data_dir):
    h, ds = setup
    monkeypatch.setattr(stages, "PIPELINE", [("c1", df_stage, "C1")])
    _run(client, h, ds)
    assert client.delete("/api/datasets", headers=h).status_code == 204
    assert list(tmp_data_dir.rglob("*.bin")) == []


def test_submit_failure_marks_run_failed_and_503(client, setup, monkeypatch):
    h, ds = setup

    def boom(run_id):
        raise RuntimeError("pool is shut down")

    monkeypatch.setattr("app.runs.service.executor.submit_run", boom)
    r = _run(client, h, ds)
    assert r.status_code == 503 and r.json()["code"] == "run_submit_failed"
    runs = client.get("/api/runs", headers=h).json()
    assert [x["status"] for x in runs] == ["failed"]


def test_active_run_cap_returns_429(client, setup, monkeypatch):
    h, ds = setup
    monkeypatch.setattr("app.runs.service.executor.submit_run", lambda run_id: None)  # runs stay queued
    for _ in range(3):
        assert _run(client, h, ds).status_code == 201
    r = _run(client, h, ds)
    assert r.status_code == 429 and r.json()["code"] == "too_many_active_runs"
    other, ds2 = make_dataset(client, "other@x.com")  # the cap is per user
    assert _run(client, other, ds2).status_code == 201


def test_finished_runs_do_not_count_toward_cap(client, setup, monkeypatch):
    h, ds = setup
    monkeypatch.setattr(stages, "PIPELINE", [("q", ok_stage("q"), "Q")])
    for _ in range(5):
        assert _run(client, h, ds).status_code == 201


def test_delete_dataset_removes_cleaned_file_of_committed_run(client, setup, tmp_data_dir, db):
    """A run that committed its cleaned_path just before the delete must not leave an orphan file."""
    from app.datasets.models import Dataset
    from app.datasets.storage import store_encrypted

    h, ds = setup
    row = db.get(Dataset, uuid.UUID(ds))
    run = AnalysisRun(owner_id=row.owner_id, dataset_id=row.id, features=["data_quality"], status="done",
                      cleaned_path=store_encrypted(row.owner_id, b"a,b\n1,2\n"))
    db.add(run)
    db.commit()
    assert len(list(tmp_data_dir.rglob("*.bin"))) == 2
    assert client.delete(f"/api/datasets/{ds}", headers=h).status_code == 204
    assert list(tmp_data_dir.rglob("*.bin")) == []
