import pickle
import time

import numpy as np
import pandas as pd
import pytest
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

from app.models import foundation
from app.models import train as train_module
from app.simulate import counterfactual, model_whatif, service
from app.simulate.cache import whatif_cache
from tests.datasets.test_datasets_api import auth_headers
from tests.models.test_foundation import _classification, _gpu, _install_fakes
from tests.simulate.helpers import simulate
from tests.simulate.test_simulate_api import _config, clf, frm, reg  # noqa: F401  (fixtures)


def _drivers(n_numeric=3, categories=("x", "y", "z")):
    drivers = [{"name": f"n{i}", "kind": "numeric", "min": 0.0, "max": 10.0, "step": 0.1, "p5": 1.0, "p95": 9.0,
                "baseline": 5.0} for i in range(n_numeric)]
    drivers.append({"name": "grp", "kind": "categorical", "categories": list(categories), "baseline": categories[0]})
    return drivers


def _entry(task, drivers=None, fit_rows=400):
    drivers = drivers or _drivers()
    rng = np.random.default_rng(0)
    X = pd.DataFrame({d["name"]: rng.uniform(0, 10, fit_rows) for d in drivers if d["kind"] == "numeric"})
    X["grp"] = rng.choice(["x", "y", "z"], fit_rows)
    signal = X["n0"] * 2 + X["n1"] + (X["grp"] == "z") * 6
    prep = ColumnTransformer([("c", OneHotEncoder(handle_unknown="ignore"), ["grp"])], remainder="passthrough")
    if task == "classification":
        y = np.where(signal > 20, "late", "ok")
        pipe = Pipeline([("p", prep), ("m", LogisticRegression(max_iter=1000, C=10))])
    else:
        y = signal
        pipe = Pipeline([("p", prep), ("m", Ridge())])
    pipe.fit(X, y)
    row = {d["name"]: d["baseline"] for d in drivers}
    return model_whatif.ModelEntry(pipe, row, task, None, {}, None), drivers


def test_classification_flip_with_at_most_two_changes():
    entry, drivers = _entry("classification")
    assert model_whatif.score_many(entry, [{}])[0]["predicted_class"] == "ok"
    res = counterfactual.suggest(entry, drivers, {}, counterfactual.parse_goal(entry, {"target_class": "late"}))
    assert res["found"] and 1 <= len(res["suggestions"]) <= counterfactual.MAX_SUGGESTIONS
    for s in res["suggestions"]:
        assert 1 <= len(s["changes"]) <= 2 and s["achieved"] and s["output"]["predicted_class"] == "late"
    assert len(res["suggestions"][0]["changes"]) == 1  # fewest changes first
    assert res["note"] and res["current"]["predicted_class"] == "ok"


def test_regression_plus_ten_percent_goal():
    entry, drivers = _entry("regression")
    res = counterfactual.suggest(entry, drivers, {}, counterfactual.parse_goal(entry, {"change_pct": 10}))
    cur = res["current"]["value"]
    assert res["found"] and res["goal"]["target_value"] == pytest.approx(cur + 0.1 * abs(cur))
    assert all(s["output"]["value"] >= res["goal"]["target_value"] for s in res["suggestions"])
    down = counterfactual.suggest(entry, drivers, {}, {"change_pct": -10})
    assert all(s["output"]["value"] <= down["goal"]["target_value"] for s in down["suggestions"])


def test_unreachable_goal_returns_closest_attempt_flagged():
    entry, drivers = _entry("regression")
    res = counterfactual.suggest(entry, drivers, {}, {"change_pct": 1000})
    assert res["found"] is False and len(res["suggestions"]) == 1 and res["suggestions"][0]["achieved"] is False


def test_suggestions_respect_observed_bounds_and_are_deterministic():
    entry, drivers = _entry("regression")
    goal = {"change_pct": 20}
    a = counterfactual.suggest(entry, drivers, {}, goal)
    assert a == counterfactual.suggest(entry, drivers, {}, goal)
    by = {d["name"]: d for d in drivers}
    for s in a["suggestions"]:
        for c in s["changes"]:
            d = by[c["driver"]]
            if d["kind"] == "numeric":
                assert d["min"] <= c["to"] <= d["max"]
            else:
                assert c["to"] in d["categories"]
            assert c["to"] != c["from"]


def test_at_most_300_evaluations():
    drivers = _drivers(5, categories=tuple(f"c{i}" for i in range(20)))
    entry, _ = _entry("regression", drivers)
    seen = {"rows": 0}
    inner = entry.pipeline.predict

    def spy(frame):
        seen["rows"] += len(frame)
        return inner(frame)
    entry.pipeline.predict = spy
    # a goal no single change reaches keeps every improving driver in the pair pool
    res = counterfactual.suggest(entry, drivers, {}, {"change_pct": 1000})
    assert seen["rows"] == res["evaluations"] <= counterfactual.MAX_EVALUATIONS
    assert seen["rows"] > 100


def test_goal_validation():
    entry, _ = _entry("classification")
    for goal in ({}, {"change_pct": 5}, {"target_class": "nope"}, {"target_class": 3}):
        with pytest.raises(Exception) as exc:
            counterfactual.parse_goal(entry, goal)
        assert exc.value.status_code == 400
    reg_entry, _ = _entry("regression")
    for goal in ({}, {"change_pct": 0}, {"change_pct": "x"}, {"change_pct": True}, {"change_pct": 5000},
                 {"target_class": "a"}):
        with pytest.raises(Exception) as exc:
            counterfactual.parse_goal(reg_entry, goal)
        assert exc.value.status_code == 400


def _post(client, h, rid, body):
    return client.post(f"/api/runs/{rid}/whatif/counterfactual", json=body, headers=h)


def test_api_regression_note_range_and_speed(client, reg):
    h, rid = reg
    r = _post(client, h, rid, {"goal": {"change_pct": 10}})
    assert r.status_code == 200, r.text
    start = time.perf_counter()
    r = _post(client, h, rid, {"goal": {"change_pct": 10}})  # warm: the model is cached
    assert time.perf_counter() - start < 1.0
    body = r.json()
    assert body["note"] and body["model_note"] is None and body["evaluations"] <= 300
    assert all("range" in s["output"] for s in body["suggestions"]) and "range" in body["current"]
    names = {d["name"] for d in _config(client, h, rid)["drivers"]}
    assert all(c["driver"] in names for s in body["suggestions"] for c in s["changes"])


def test_api_classification_and_bad_goal(client, clf):
    h, rid = clf
    r = _post(client, h, rid, {"goal": {"target_class": "on_time"}})
    assert r.status_code == 200 and r.json()["note"]
    assert all("likely_set" in s["output"] for s in r.json()["suggestions"])
    assert _post(client, h, rid, {"goal": {"target_class": "zzz"}}).json()["code"] == "unknown_class"
    assert _post(client, h, rid, {"goal": {"change_pct": 5}}).json()["code"] == "invalid_goal"
    assert _post(client, h, rid, {"inputs": {"nope": 1}, "goal": {"target_class": "late"}}).json()["code"] == "unknown_driver"


def test_api_owner_scoped_404_and_formula_400(client, reg, frm):  # noqa: F811
    h, rid = reg
    other = auth_headers(client, "other-cf@x.com")
    assert _post(client, other, rid, {"goal": {"change_pct": 5}}).status_code == 404
    assert _post(client, h, "00000000-0000-0000-0000-000000000000", {"goal": {"change_pct": 5}}).status_code == 404
    hf, rf = frm
    r = _post(client, hf, rf, {"goal": {"change_pct": 5}})
    assert r.status_code == 400 and r.json()["code"] == "counterfactual_unavailable"


def test_unusable_stored_model_is_409_not_500(client, reg, monkeypatch):
    h, rid = reg
    whatif_cache.clear()

    def boom(path):
        raise ModuleNotFoundError("No module named 'torch'")
    monkeypatch.setattr(service, "load_pipeline", boom)
    for r in (_post(client, h, rid, {"goal": {"change_pct": 5}}), simulate(client, h, rid, {})):
        assert r.status_code == 409 and r.json()["code"] == "whatif_unavailable"
        assert "GPU backend" in r.json()["message"]


def test_scoring_failure_at_predict_time_is_409(client, reg, monkeypatch):
    h, rid = reg
    assert simulate(client, h, rid, {}).status_code == 200  # loaded and cached

    def boom(*a, **k):
        raise RuntimeError("CUDA out of memory")
    monkeypatch.setattr(model_whatif, "score_many", boom)
    monkeypatch.setattr(model_whatif, "simulate", boom)
    assert _post(client, h, rid, {"goal": {"change_pct": 5}}).status_code == 409
    assert simulate(client, h, rid, {}).json()["code"] == "whatif_unavailable"


def test_tabicl_win_deploys_the_best_cpu_model(monkeypatch):
    """A (fake) TabICL win must leave a stored model that loads without torch, plus the note saying why."""
    _gpu(monkeypatch)
    _install_fakes(monkeypatch)
    real = train_module.apply_tie_rule

    def tabicl_wins(rows, primary, skewed, baseline):
        _, tied = real(rows, primary, skewed, baseline)
        return next(r for r in rows if r["model"] == foundation.MODEL), tied
    monkeypatch.setattr(train_module, "apply_tie_rule", tabicl_wins)
    X, y = _classification()
    res, pipe = train_module.train_and_select(X, y, "classification")
    assert res["best_model"] == "tabicl" and res["whatif_model"] not in ("tabicl", "baseline")
    assert res["model_note"].startswith("What-if uses ") and res["model_note"].endswith(
        "because the deep-learning model needs the GPU backend")
    assert b"foundation" not in pickle.dumps(pipe)  # no reference to the GPU adapter module
    assert res["prediction_set"] is not None
