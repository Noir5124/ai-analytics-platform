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
from tests.models.test_foundation import _classification, _gpu, _install_fakes, _reset_fake  # noqa: F401 (autouse fixture)
from tests.simulate.helpers import simulate
from tests.simulate.test_simulate_api import _config, clf, frm, reg  # noqa: F401  (fixtures)


def _drivers(n_numeric=3, categories=("x", "y", "z")):
    drivers = [{"name": f"n{i}", "kind": "numeric", "min": 0.0, "max": 10.0, "step": 0.1, "p5": 1.5, "p95": 8.5,
                "baseline": 5.0} for i in range(n_numeric)]
    drivers.append({"name": "grp", "kind": "categorical", "categories": list(categories), "baseline": categories[0]})
    return drivers


def _entry(task, drivers=None, fit_rows=400):
    drivers = drivers or _drivers()
    rng = np.random.default_rng(0)
    X = pd.DataFrame({d["name"]: rng.uniform(0, 10, fit_rows) for d in drivers if d["kind"] == "numeric"})
    cats = next(d for d in drivers if d["kind"] == "categorical")["categories"]
    X["grp"] = rng.choice(cats, fit_rows)
    extra = sum((0.5 * X[c] for c in X.columns if c not in ("n0", "n1", "grp")), 0 * X["n0"])
    signal = X["n0"] * 2 + X["n1"] + extra + X["grp"].map({c: 3.0 * i for i, c in enumerate(cats)})
    prep = ColumnTransformer([("c", OneHotEncoder(handle_unknown="ignore"), ["grp"])], remainder="passthrough")
    if task == "classification":
        y = np.where(signal > 22, "late", "ok")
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
    drivers = _drivers(5, categories=tuple(f"c{i}" for i in range(20)))  # 6 drivers: the largest search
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
    assert seen["rows"] > 240  # near the cap: 1 + 5x20 + 19 singles + 15 pairs x 9


def test_already_met_and_zero_base_goals():
    entry, drivers = _entry("classification")
    res = counterfactual.suggest(entry, drivers, {}, {"target_class": "ok"})
    assert res["already_achieved"] is True and res["suggestions"] == [] and res["evaluations"] == 1
    zero = model_whatif.ModelEntry(Pipeline([("m", Ridge())]).fit(pd.DataFrame({"n0": [0.0, 1.0]}), [0.0, 0.0]),
                                   {"n0": 0.0}, "regression", None, {}, None)
    with pytest.raises(Exception) as exc:
        counterfactual.suggest(zero, [_drivers(1)[0]], {}, {"change_pct": 10})
    assert exc.value.code == "goal_needs_nonzero_base" and exc.value.status_code == 400


def test_top_suggestions_change_different_driver_sets_and_distance_uses_typical_spread():
    entry, drivers = _entry("regression")
    res = counterfactual.suggest(entry, drivers, {}, {"change_pct": 10})
    keys = [frozenset(c["driver"] for c in s["changes"]) for s in res["suggestions"]]
    assert len(keys) == len(set(keys)) and len(keys) > 1
    d = drivers[0]
    assert counterfactual._distance(d, 5.0, 7.0) == pytest.approx(2.0 / 7.0)  # p95 - p5
    assert counterfactual._distance({**d, "p5": 3.0, "p95": 3.0}, 5.0, 7.0) == pytest.approx(2.0 / 10.0)  # max - min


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


def test_other_load_failures_get_the_generic_message(client, reg, monkeypatch):
    h, rid = reg
    whatif_cache.clear()

    def boom(path):
        raise ValueError("corrupt")
    monkeypatch.setattr(service, "load_pipeline", boom)
    r = simulate(client, h, rid, {})
    assert r.status_code == 409 and r.json()["message"] == "This model could not be used — please re-run the analysis"


def test_scoring_failure_at_predict_time_is_409(client, reg, monkeypatch):
    h, rid = reg
    assert simulate(client, h, rid, {}).status_code == 200  # loaded and cached

    def boom(*a, **k):
        raise RuntimeError("CUDA out of memory")
    monkeypatch.setattr(model_whatif, "score_many", boom)
    monkeypatch.setattr(model_whatif, "simulate", boom)
    assert _post(client, h, rid, {"goal": {"change_pct": 5}}).status_code == 409
    assert simulate(client, h, rid, {}).json()["code"] == "whatif_unavailable"


def _tabicl_wins(monkeypatch):
    _gpu(monkeypatch)
    _install_fakes(monkeypatch)
    real = train_module.apply_tie_rule

    def wins(rows, primary, skewed, baseline):
        _, tied = real(rows, primary, skewed, baseline)
        return next(r for r in rows if r["model"] == foundation.MODEL), tied
    monkeypatch.setattr(train_module, "apply_tie_rule", wins)


def test_tabicl_win_describes_the_model_in_use_everywhere(monkeypatch):
    _tabicl_wins(monkeypatch)
    X, y = _classification()
    res, pipe = train_module.train_and_select(X, y, "classification")
    use = res["model_in_use"]
    assert res["best_scoring_model"] == "tabicl" and use not in ("tabicl", "baseline") and res["best_model"] == use
    assert res["model_in_use_note"] == (f"TabICL scored best but needs the GPU backend; results below describe "
                                        f"{train_module.MODEL_LABELS[use]}, the best model this computer can run.")
    assert res["model_note"].startswith("What-if uses ") and res["model_note"].endswith(
        "because the deep-learning model needs the GPU backend")
    rows = {r["model"]: r for r in res["leaderboard"]}
    assert rows["tabicl"]["requires_gpu"] is True and all(not r["requires_gpu"] for m, r in rows.items() if m != "tabicl")
    assert res["fit_summary"]["train"] == rows[use]["train"] and res["fit_summary"]["fit"] == rows[use]["fit"]
    assert res["weak_model"] == (rows[use]["metrics"]["f1_macro"]["mean"] - rows["baseline"]["metrics"]["f1_macro"]["mean"] < 0.05)
    assert b"foundation" not in pickle.dumps(pipe) and res["prediction_set"] is not None
    # the stored pipeline is the model in use, and the importance / confusion matrix come from the same model
    assert type(pipe.steps[-1][1]).__name__ == type(train_module._candidates("classification", X)[use].steps[-1][1]).__name__
    assert res["importance"] and sum(sum(r) for r in res["confusion_matrix"]["counts"]) > 0


def test_tabicl_win_through_the_prediction_stage(monkeypatch):
    from app.models.prediction_stage import prediction_stage
    from tests.models.helpers import prepared
    _tabicl_wins(monkeypatch)
    rng = np.random.default_rng(5)
    n = 500
    raw = pd.DataFrame({"when": pd.Timestamp("2024-01-01") + pd.to_timedelta(rng.integers(0, 300, n), unit="D"),
                        "a": rng.normal(size=n), "b": rng.normal(size=n)})
    raw["y"] = np.where(raw["a"] + rng.normal(scale=0.7, size=n) > 0, "pos", "neg")
    df, ctx = prepared(raw, ["sales_retail"], "y")
    result = prediction_stage(df, ctx)
    p = result.payload
    assert p["best_scoring_model"] == "tabicl" and p["model_record"]["algorithm"] == p["model_in_use"] == p["best_model"]
    assert p["model_in_use_note"] and p["model_record"]["metrics"]["conformal"] is not None
    cfg = model_whatif.build_config(p)
    assert cfg["model_note"] == p["model_note"]
