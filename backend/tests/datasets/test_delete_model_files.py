import uuid

import pytest

from app.datasets.storage import store_encrypted
from app.models.records import TrainedModel, save_model
from app.runs.models import AnalysisRun
from tests.runs.helpers import make_dataset


def _run_with_model(client, db, h, ds):
    run_id = client.post("/api/runs", json={"dataset_id": ds, "features": ["data_quality"]}, headers=h).json()["id"]
    run = db.get(AnalysisRun, uuid.UUID(run_id))
    path = store_encrypted(run.owner_id, b"model")
    save_model(db, run.id, kind="supervised", target="t", algorithm="a", metrics={}, feature_schema={}, model_path=path)
    db.commit()
    return path


@pytest.fixture
def setup(client, tmp_data_dir, inline_runs):
    return make_dataset(client)


def test_dataset_delete_removes_model_file(client, db, setup, tmp_data_dir):
    h, ds = setup
    path = _run_with_model(client, db, h, ds)
    assert (tmp_data_dir / path).exists()
    assert client.delete(f"/api/datasets/{ds}", headers=h).status_code == 204
    assert not (tmp_data_dir / path).exists()
    assert db.query(TrainedModel).count() == 0


def test_delete_all_removes_only_own_model_files(client, db, setup, tmp_data_dir):
    h, ds = setup
    mine = _run_with_model(client, db, h, ds)
    h2, ds2 = make_dataset(client, "b@x.com")
    theirs = _run_with_model(client, db, h2, ds2)
    assert client.delete("/api/datasets", headers=h).status_code == 204
    assert not (tmp_data_dir / mine).exists() and (tmp_data_dir / theirs).exists()
    assert db.query(TrainedModel).count() == 1
