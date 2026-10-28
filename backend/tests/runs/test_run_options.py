import dataclasses
import uuid

import pytest

from app.core.errors import AppError
from app.datasets.models import DatasetProfile, effective_columns
from app.models.records import TrainedModel, WhatIfScenario, get_run_model, save_model
from app.runs import features as features_mod
from app.runs.models import AnalysisRun
from app.runs.options import validate_options
from tests.runs.helpers import make_dataset


@pytest.fixture
def setup(client, tmp_data_dir, inline_runs, monkeypatch):
    monkeypatch.setattr(
        features_mod, "FEATURES", [dataclasses.replace(f, available=True) for f in features_mod.FEATURES])
    return make_dataset(client)


def _post(client, h, ds, features, options=None):
    body = {"dataset_id": ds, "features": features}
    if options is not None:
        body["options"] = options
    return client.post("/api/runs", json=body, headers=h)


def _target(client, h, ds):
    return client.get(f"/api/datasets/{ds}/targets", headers=h).json()[0]["column"]


def test_no_options_stored_empty(client, setup):
    h, ds = setup
    r = _post(client, h, ds, ["data_quality"])
    assert r.status_code == 201 and r.json()["options"] == {}


def test_prediction_target_required_and_valid(client, setup):
    h, ds = setup
    r = _post(client, h, ds, ["prediction"], {})
    assert r.status_code == 400 and r.json()["code"] == "invalid_option"
    assert r.json()["details"]["option"] == "prediction.target"
    assert _post(client, h, ds, ["prediction"], {"prediction": {"target": "nope"}}).status_code == 400
    cols = client.get(f"/api/datasets/{ds}", headers=h).json()["profile"]["columns"]
    ident = next(n for n, c in cols.items() if c["type"] == "id")
    r = _post(client, h, ds, ["prediction"], {"prediction": {"target": ident}})
    assert r.status_code == 400 and r.json()["code"] == "invalid_option"
    assert _post(client, h, ds, ["prediction"], {"prediction": {"target": 5}}).status_code == 400
    assert _post(client, h, ds, ["prediction"], {"prediction": {"target": "x", "bogus": 1}}).status_code == 400


def test_prediction_and_forecast_options_stored(client, setup, db):
    h, ds = setup
    target = _target(client, h, ds)
    opts = {"prediction": {"target": target}, "forecast": {"metric": "revenue", "horizon": 6}}
    r = _post(client, h, ds, ["prediction", "forecast"], opts)
    assert r.status_code == 201 and r.json()["options"] == opts
    assert db.get(AnalysisRun, uuid.UUID(r.json()["id"])).options == opts


def test_forecast_horizon_default_and_bounds(client, setup):
    h, ds = setup
    assert _post(client, h, ds, ["forecast"]).json()["options"] == {"forecast": {"horizon": 3}}
    for bad in (0, 13, "3", 2.5, True):
        r = _post(client, h, ds, ["forecast"], {"forecast": {"horizon": bad}})
        assert r.status_code == 400 and r.json()["code"] == "invalid_option", bad
    assert _post(client, h, ds, ["forecast"], {"forecast": {"horizon": 12}}).status_code == 201
    assert _post(client, h, ds, ["forecast"], {"forecast": {"metric": ""}}).status_code == 400


def test_options_of_unselected_features_dropped(client, setup):
    h, ds = setup
    r = _post(client, h, ds, ["data_quality"], {"forecast": {"horizon": 99}})
    assert r.status_code == 201 and r.json()["options"] == {}
    assert _post(client, h, ds, ["data_quality"], {"mystery": {}}).status_code == 400


def test_whatif_needs_prediction_or_kpis(client, setup):
    h, ds = setup
    r = _post(client, h, ds, ["whatif"])
    assert r.status_code == 400 and r.json()["code"] == "invalid_option"
    assert "What-if needs Prediction or KPIs" in r.json()["message"]
    assert _post(client, h, ds, ["whatif", "kpis"]).status_code == 201
    target = _target(client, h, ds)
    assert _post(client, h, ds, ["whatif", "prediction"], {"prediction": {"target": target}}).status_code == 201


def test_unavailable_feature_rejected(client, tmp_data_dir, monkeypatch):
    monkeypatch.setattr(features_mod, "FEATURES", [dataclasses.replace(f, available=f.id != "whatif")
                                                   for f in features_mod.FEATURES])
    h, ds = make_dataset(client)
    r = client.post("/api/runs", json={"dataset_id": ds, "features": ["whatif"]}, headers=h)
    assert r.status_code == 400 and r.json()["code"] == "feature_unavailable"


def test_validate_options_direct(db, client, tmp_data_dir):
    _h, ds = make_dataset(client)
    cols = effective_columns(db.get(DatasetProfile, uuid.UUID(ds)))
    assert validate_options({}, ["kpis"], cols) == {}
    with pytest.raises(AppError) as exc:
        validate_options({"forecast": []}, ["forecast"], cols)
    assert exc.value.code == "invalid_option"


def test_records_save_get_and_cascade(client, db, setup):
    h, ds = setup
    rid = uuid.UUID(_post(client, h, ds, ["data_quality"]).json()["id"])
    assert get_run_model(db, rid, "supervised") is None
    m = save_model(db, rid, kind="supervised", target="revenue", algorithm="rf", metrics={"r2": 0.5},
                   feature_schema={"features": []}, model_path="u/m.bin")
    assert get_run_model(db, rid, "supervised").id == m.id
    assert get_run_model(db, rid, "forecast") is None
    db.add(WhatIfScenario(run_id=rid, name="s", inputs={}, outputs={}))
    db.flush()
    db.delete(db.get(AnalysisRun, rid))
    db.flush()
    db.expire_all()
    assert db.query(TrainedModel).count() == 0 and db.query(WhatIfScenario).count() == 0
