import json
import time
import uuid

import numpy as np
import pandas as pd
import pytest

from app.datasets.models import Dataset
from app.datasets.storage import load_decrypted
from app.models.features import PredictionError
from app.models.prediction_stage import prediction_stage
from app.models.records import TrainedModel
from app.models.store import load_pipeline
from app.pipeline import stages
from app.runs import executor
from app.runs.models import AnalysisRun, RunResult
from tests.models.helpers import prepared, sample, synthetic
from tests.runs.helpers import make_dataset


def test_regression_on_sales_sample():
    df, ctx = sample("sales_retail.csv", ["sales_retail"], "revenue")
    res = prediction_stage(df, ctx)
    p = res.payload
    assert p["task"] == "regression" and p["target"] == "revenue"
    assert len(p["leaderboard"]) == 4
    base = next(r for r in p["leaderboard"] if r["model"] == "baseline")
    assert abs(base["metrics"]["r2"]["mean"]) < 0.1  # ~0; fold means of a mean-guess are slightly negative on skewed revenue
    assert p["rows_used"] > 100 and "model" in res.artifacts
    assert any(c["id"] == "prediction_actual_vs_predicted" for c in p["charts"])


def test_classification_on_logistics_sample():
    df, ctx = sample("delivery_logistics.csv", ["delivery_logistics"], "delivery_status")
    p = prediction_stage(df, ctx).payload
    assert p["task"] == "classification" and set(p["classes"]) == {"late", "on_time"}
    assert p["rows_dropped_imputed"] > 0  # some statuses were missing and filled in by cleaning: never trained on
    assert any(c["id"] == "prediction_confusion" for c in p["charts"])
    assert p["contains_points"] is False


def test_imputed_target_rows_dropped_in_stage():
    raw = synthetic().assign(y=lambda d: d.a * 2 + d.b)
    raw.loc[raw.index[:10], "y"] = np.nan
    df, ctx = prepared(raw, ["sales_retail"], "y")
    p = prediction_stage(df, ctx).payload
    assert p["rows_dropped_imputed"] == 10 and p["rows_used"] == 590


def test_stage_does_not_mutate_inputs():
    df, ctx = sample("sales_retail.csv", ["sales_retail"], "revenue")
    before_df, before_raw = df.copy(), ctx.raw_df.copy()
    prediction_stage(df, ctx)
    pd.testing.assert_frame_equal(df, before_df)
    pd.testing.assert_frame_equal(ctx.raw_df, before_raw)


def test_missing_target_option_fails():
    df, ctx = sample("sales_retail.csv", ["sales_retail"], "revenue")
    ctx.options = {}
    with pytest.raises(PredictionError):
        prediction_stage(df, ctx)


def test_payload_privacy_and_json_safety():
    raw = synthetic(n=2000).assign(order_id=[f"ORD-SECRET-{i}" for i in range(2000)], y=lambda d: d.a * 2 + d.b * 3 + np.random.default_rng(1).normal(size=2000))
    df, ctx = prepared(raw, ["sales_retail"], "y")
    p = prediction_stage(df, ctx).payload
    assert "ORD-SECRET" not in json.dumps(p, allow_nan=False)
    assert len(p["holdout_points"]) <= 500 and p["contains_points"] is True
    scatter = next(c for c in p["charts"] if c["type"] == "scatter")
    assert scatter["contains_points"] is True and len(scatter["data"]) <= 500
    assert all(c["type"] in ("hbar", "scatter", "heatmap") for c in p["charts"])
    cats = [i for i in p["feature_schema"]["inputs"] if i["kind"] == "categorical"]
    assert cats and all(len(c["categories"]) <= 20 for c in cats)
    nums = {i["name"]: i for i in p["feature_schema"]["inputs"] if i["kind"] == "numeric"}
    assert nums["a"]["min"] <= nums["a"]["p5"] <= nums["a"]["median"] <= nums["a"]["p95"] <= nums["a"]["max"]


def test_pipeline_registers_prediction_last():
    assert [(s[0], s[3]) for s in stages.PIPELINE][-1] == ("prediction", "prediction")


def _make_run(db, ds_id, target):
    ds = db.get(Dataset, uuid.UUID(ds_id))
    run = AnalysisRun(owner_id=ds.owner_id, dataset_id=ds.id, features=["prediction"], status="queued",
                      options={"prediction": {"target": target}})
    db.add(run)
    db.commit()
    return run


def test_model_artifact_persisted_and_loadable(client, tmp_data_dir, db, run_session_factory):
    _, ds = make_dataset(client)
    run = _make_run(db, ds, "revenue")
    executor.execute_run(run.id, run_session_factory)
    db.refresh(run)
    assert run.status == "done", run.stage_errors
    model = db.query(TrainedModel).filter_by(run_id=run.id).one()
    assert model.kind == "supervised" and model.target == "revenue" and model.model_path
    stored = db.query(RunResult).filter_by(run_id=run.id, module="prediction").one().payload
    assert "model_record" not in stored
    assert not (tmp_data_dir / model.model_path).read_bytes().startswith(b"\x80")  # encrypted, not a raw pickle
    assert len(load_decrypted(model.model_path)) > 0
    pipe = load_pipeline(model.model_path)
    inputs = model.feature_schema["inputs"]
    row = pd.DataFrame([{i["name"]: (i["median"] if i["kind"] == "numeric" else i["mode"]) for i in inputs}])
    assert np.isfinite(pipe.predict(row)[0])


def test_artifact_removed_when_save_fails(client, tmp_data_dir, db, run_session_factory, monkeypatch):
    _, ds = make_dataset(client)
    run = _make_run(db, ds, "revenue")
    before = set(tmp_data_dir.rglob("*.bin"))

    def boom(*a, **k):
        raise RuntimeError("db gone")

    monkeypatch.setattr(executor, "save_model", boom)
    executor.execute_run(run.id, run_session_factory)
    assert set(tmp_data_dir.rglob("*.bin")) - before == set()


@pytest.mark.slow
def test_prediction_performance():
    rng = np.random.default_rng(0)
    n = 50_000
    df = pd.DataFrame({f"n{i}": rng.normal(size=n) for i in range(24)})
    for i in range(6):
        df[f"c{i}"] = rng.choice([f"v{j}" for j in range(8)], n)
    df["y"] = df["n0"] * 2 + df["n1"] + (df["c0"] == "v1") + rng.normal(size=n)
    d, ctx = prepared(df, ["sales_retail"], "y")
    start = time.perf_counter()
    p = prediction_stage(d, ctx).payload
    assert time.perf_counter() - start < 120
    assert p["sample_capped"] is False and p["rows_used"] == 50_000
