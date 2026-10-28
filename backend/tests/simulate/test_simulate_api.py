import time

import pytest

from app.simulate import service
from app.simulate.cache import MAX_ENTRIES, LruCache, whatif_cache
from tests.simulate.helpers import dataset, run, simulate


@pytest.fixture
def reg(client, tmp_data_dir, inline_runs):
    whatif_cache.clear()
    h, ds = dataset(client, "reg@x.com")
    rid = run(client, h, ds, ["kpis", "prediction", "whatif"], {"prediction": {"target": "revenue"}})
    return h, rid


@pytest.fixture
def clf(client, tmp_data_dir, inline_runs):
    whatif_cache.clear()
    h, ds = dataset(client, "clf@x.com", "delivery_logistics.csv", "delivery_logistics")
    rid = run(client, h, ds, ["prediction", "whatif"], {"prediction": {"target": "delivery_status"}})
    return h, rid


@pytest.fixture
def frm(client, tmp_data_dir, inline_runs):
    whatif_cache.clear()
    h, ds = dataset(client, "frm@x.com")
    rid = run(client, h, ds, ["kpis", "whatif"])
    return h, rid


def _config(client, h, rid):
    return client.get(f"/api/runs/{rid}/results", headers=h).json()["whatif"]


def test_model_config_published(client, reg):
    h, rid = reg
    cfg = _config(client, h, rid)
    assert cfg["mode"] == "model" and cfg["task"] == "regression" and cfg["target"] == "revenue"
    assert cfg["baseline_output"] is None and cfg["error_band"] > 0
    assert 0 < len(cfg["drivers"]) <= 6
    num = next(d for d in cfg["drivers"] if d["kind"] == "numeric")
    assert num["min"] <= num["p5"] <= num["baseline"] <= num["p95"] <= num["max"] and num["step"] > 0


def test_model_mode_regression(client, reg):
    h, rid = reg
    cfg = _config(client, h, rid)
    b = simulate(client, h, rid, {}).json()
    assert b["delta"] == 0 and b["output"]["value"] == b["baseline_output"]["value"]
    assert b["output"]["error_band"] == cfg["error_band"]
    num = next(d for d in cfg["drivers"] if d["kind"] == "numeric")
    r = simulate(client, h, rid, {num["name"]: num["p5"] if num["baseline"] != num["p5"] else num["p95"]}).json()
    assert r["baseline_output"] == b["baseline_output"]
    assert r["delta"] == pytest.approx(r["output"]["value"] - r["baseline_output"]["value"])


def test_model_mode_classification(client, clf):
    h, rid = clf
    cfg = _config(client, h, rid)
    assert cfg["mode"] == "model" and cfg["task"] == "classification" and cfg["error_band"] is None
    r = simulate(client, h, rid, {}).json()
    probs = r["output"]["probabilities"]
    assert set(probs) == {"late", "on_time"} and sum(probs.values()) == pytest.approx(1)
    assert r["output"]["predicted_class"] in probs
    assert all(v == 0 for v in r["delta"].values())
    num = next(d for d in cfg["drivers"] if d["kind"] == "numeric")
    moved = simulate(client, h, rid, {num["name"]: num["max"]}).json()
    assert sum(moved["delta"].values()) == pytest.approx(0, abs=1e-9)


def test_simulate_rejects_out_of_range(client, reg):
    h, rid = reg
    num = next(d for d in _config(client, h, rid)["drivers"] if d["kind"] == "numeric")
    r = simulate(client, h, rid, {num["name"]: num["max"] * 10 + 1e6})
    assert r.status_code == 400 and r.json()["code"] == "out_of_range"
    assert r.json()["details"] == {"driver": num["name"], "min": num["min"], "max": num["max"]}
    assert simulate(client, h, rid, {num["name"]: num["min"] - 1e6}).status_code == 400
    assert simulate(client, h, rid, {num["name"]: "abc"}).json()["code"] == "invalid_value"
    assert simulate(client, h, rid, {num["name"]: True}).json()["code"] == "invalid_value"
    big = client.post(f"/api/runs/{rid}/whatif/simulate", content='{"inputs": {"%s": %s}}' % (num["name"], "1" + "0" * 400),
                      headers={**h, "Content-Type": "application/json"})
    assert big.status_code == 400 and big.json()["code"] == "invalid_value"


def test_unknown_driver_and_category(client, reg):
    h, rid = reg
    cfg = _config(client, h, rid)
    r = simulate(client, h, rid, {"not_a_column": 1})
    assert r.status_code == 400 and r.json()["code"] == "unknown_driver"
    cat = next(d for d in cfg["drivers"] if d["kind"] == "categorical")
    r = simulate(client, h, rid, {cat["name"]: "ZZZ-not-a-category"})
    assert r.status_code == 400 and r.json()["code"] == "unknown_category"
    assert simulate(client, h, rid, {cat["name"]: cat["categories"][0]}).status_code == 200


def test_near_edge_warning(client, reg):
    h, rid = reg
    num = next(d for d in _config(client, h, rid)["drivers"] if d["kind"] == "numeric" and d["max"] > d["p95"])
    assert simulate(client, h, rid, {num["name"]: num["baseline"]}).json()["warnings"] == []
    edge = simulate(client, h, rid, {num["name"]: num["max"]}).json()
    assert edge["warnings"] == [{"driver": num["name"], "kind": "near_edge"}]


def test_formula_mode_cost_plus_ten_percent(client, frm):
    h, rid = frm
    cfg = _config(client, h, rid)
    assert cfg["mode"] == "formula" and cfg["baseline_output"] is None
    cost = next(d for d in cfg["drivers"] if d["name"] == "cost")
    assert (cost["kind"], cost["min"], cost["max"], cost["step"], cost["baseline"]) == ("percent", -50, 50, 5, 0)
    r = simulate(client, h, rid, {"cost": 10}).json()
    kpis = {k["id"]: k for k in r["output"]["kpis"]}
    assert "gross_profit" in kpis and "gross_margin_pct" in kpis
    assert "total_revenue" not in kpis and "units_sold" not in kpis  # they do not read a moved column
    assert {k["id"] for k in r["baseline_output"]["kpis"]} == set(kpis)
    k = kpis["gross_profit"]
    assert k["delta"] == pytest.approx(k["value"] - k["baseline_value"]) and k["delta"] < 0
    assert simulate(client, h, rid, {}).json()["output"] == {"kpis": []}


def test_formula_cost_scales_exactly(client, frm):
    """Profit = revenue - cost; with cost +10% it must equal revenue - 1.1 * cost computed independently."""
    h, rid = frm
    out = simulate(client, h, rid, {"cost": 10}).json()
    entry = next(v for key, v in whatif_cache._items.items() if key[1] == "formula")
    revenue, cost = entry.df["revenue"].sum(), entry.df["cost"].sum()
    profit = next(k for k in out["output"]["kpis"] if k["id"] == "gross_profit")
    assert profit["baseline_value"] == pytest.approx(revenue - cost, rel=1e-5)
    assert profit["value"] == pytest.approx(revenue - cost * 1.1, rel=1e-5)


def test_percent_range_enforced(client, frm):
    h, rid = frm
    r = simulate(client, h, rid, {"cost": 51})
    assert r.status_code == 400 and r.json()["details"] == {"driver": "cost", "min": -50, "max": 50}
    assert simulate(client, h, rid, {"cost": 48}).json()["warnings"] == [{"driver": "cost", "kind": "large_change"}]


def test_ownership_and_missing_runs_404(client, reg):
    h, rid = reg
    other, _ = dataset(client, "intruder@x.com")
    assert simulate(client, other, rid, {}).status_code == 404
    assert client.get(f"/api/runs/{rid}/whatif/scenarios", headers=other).status_code == 404
    assert client.post(f"/api/runs/{rid}/whatif/scenarios", json={"name": "x", "inputs": {}},
                       headers=other).status_code == 404
    assert simulate(client, h, "00000000-0000-0000-0000-000000000000", {}).status_code == 404
    assert simulate(client, h, "nope", {}).status_code == 404
    assert client.post(f"/api/runs/{rid}/whatif/simulate", json={"inputs": {}}).status_code == 401


def test_run_without_whatif_result_is_409(client, tmp_data_dir, inline_runs):
    h, ds = dataset(client, "n@x.com")
    rid = run(client, h, ds, ["kpis"])
    r = simulate(client, h, rid, {})
    assert r.status_code == 409 and r.json()["code"] == "whatif_unavailable"


def test_cache_hit_path_and_speed(client, reg, monkeypatch):
    h, rid = reg
    assert simulate(client, h, rid, {}).status_code == 200  # warm
    monkeypatch.setattr(service, "load_pipeline", lambda p: pytest.fail("cache miss"))
    start = time.perf_counter()
    for _ in range(5):
        assert simulate(client, h, rid, {}).status_code == 200
    assert (time.perf_counter() - start) / 5 < 0.5


def test_lru_evicts_oldest_and_loads_once():
    c, calls = LruCache(2), []

    def load(v):
        calls.append(v)
        return v

    assert c.get_or_load(("a",), lambda: load(1)) == 1
    c.get_or_load(("b",), lambda: load(2))
    c.get_or_load(("a",), lambda: load(9))  # hit, refreshes a
    c.get_or_load(("c",), lambda: load(3))  # evicts b
    assert ("a",) in c and ("c",) in c and ("b",) not in c and len(c) == 2 and calls == [1, 2, 3]
    assert MAX_ENTRIES == 8


def test_fallback_warning_when_prediction_has_no_model(client, tmp_data_dir, inline_runs, monkeypatch):
    from app.models import prediction_stage as ps
    from app.models.features import PredictionError

    def boom(df, ctx):
        raise PredictionError("no")

    monkeypatch.setattr(ps, "prediction_stage", boom)
    whatif_cache.clear()
    h, ds = dataset(client, "fb@x.com")
    rid = run(client, h, ds, ["kpis", "prediction", "whatif"], {"prediction": {"target": "revenue"}})
    cfg = _config(client, h, rid)
    assert cfg["mode"] == "formula" and cfg["warning"].startswith("Prediction didn't produce a model")


def test_model_config_carries_leakage_flags_and_driver_source(client, reg):
    cfg = _config(client, *reg)
    assert cfg["suspiciously_good"] is False and cfg["leakage_warning"] is None
    assert cfg["drivers_from_importance"] is True and cfg["error_metric"] == "mae"


def test_leakage_warning_copied_into_whatif_config():
    from app.simulate.model_whatif import build_config

    warning = {"features": ["a"], "reason": "too good"}
    stat = {"mean": 1.0, "std": 0.1}
    prediction = {
        "task": "regression", "target": "y", "best_model": "m", "weak_model": False, "suspiciously_good": True,
        "leakage_warning": warning, "importance": [],
        "leaderboard": [{"model": "m", "metrics": {"mae": stat, "rmse": {"mean": 2.0, "std": 0.1}}}],
        "feature_schema": {"inputs": [{"name": "a", "kind": "numeric", "min": 0, "max": 10, "p5": 1, "p95": 9, "median": 5}]},
    }
    cfg = build_config(prediction)
    assert cfg["suspiciously_good"] is True and cfg["leakage_warning"] == warning
    assert cfg["drivers_from_importance"] is False  # no importance: drivers are just the columns in order
    assert cfg["error_band"] == 1.0 and cfg["error_metric"] == "mae"
    del prediction["leaderboard"][0]["metrics"]["mae"]
    cfg = build_config(prediction)
    assert cfg["error_band"] == 2.0 and cfg["error_metric"] == "rmse"


def test_config_carries_the_measured_range_coverage():
    from app.simulate.model_whatif import build_config

    stat = {"mean": 1.0, "std": 0.1}
    prediction = {
        "task": "regression", "target": "y", "best_model": "m", "weak_model": False, "importance": [],
        "leaderboard": [{"model": "m", "metrics": {"mae": stat}}],
        "feature_schema": {"inputs": [{"name": "a", "kind": "numeric", "min": 0, "max": 10, "p5": 1, "p95": 9, "median": 5}]},
    }
    assert build_config(prediction)["range_coverage"] is None
    assert build_config({**prediction, "interval": {"holdout_coverage": 0.85}})["range_coverage"] == 0.85
    assert build_config({**prediction, "prediction_set": {"holdout_coverage": 0.88}})["range_coverage"] == 0.88


def test_formula_drivers_have_no_typical_range_and_flag_large_changes(client, frm):
    h, rid = frm
    cfg = _config(client, h, rid)
    cost = next(d for d in cfg["drivers"] if d["name"] == "cost")
    assert "p5" not in cost and "p95" not in cost and cost["large_change"] == 45
    assert simulate(client, h, rid, {"cost": 40}).json()["warnings"] == []
    assert simulate(client, h, rid, {"cost": 50}).json()["warnings"] == [{"driver": "cost", "kind": "large_change"}]


def test_simulate_returns_a_range_for_regression_and_a_set_for_classification(client, reg, clf):
    h, rid = reg
    out = simulate(client, h, rid, {}).json()
    for part in (out["output"], out["baseline_output"]):
        assert part["range"]["low"] <= part["value"] <= part["range"]["high"] and part["range"]["level"] == 0.9
    h, rid = clf
    out = simulate(client, h, rid, {}).json()
    likely = out["output"]["likely_set"]
    assert likely and out["output"]["predicted_class"] in likely and set(likely) <= set(out["output"]["probabilities"])
