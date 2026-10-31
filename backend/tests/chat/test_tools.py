import json
import uuid

import pytest
from sqlalchemy import delete, select

from app.auth.models import User
from app.chat.tools import TOOL_SPECS, run_tool
from app.runs.models import RunResult
from app.runs.service import get_results
from tests.runs.helpers import make_dataset
from tests.simulate.helpers import dataset, run


def _owner(db, email):
    return db.scalar(select(User.id).where(User.email == email))


def _put(db, rid, module, payload):
    """Store `payload` as the run's result for `module` (replacing any existing one)."""
    row = db.scalar(select(RunResult).where(RunResult.run_id == uuid.UUID(rid), RunResult.module == module))
    if row is None:
        db.add(RunResult(run_id=uuid.UUID(rid), module=module, payload=payload))
    else:
        row.payload = payload
    db.commit()


@pytest.fixture
def real(client, db, tmp_data_dir, inline_runs):
    """A real finished run on the sales sample: KPIs, segments, trends, and the formula-mode what-if."""
    h, ds = dataset(client, "tools@x.com")
    rid = run(client, h, ds, ["kpis", "segments", "trends", "whatif"])
    return _owner(db, "tools@x.com"), rid


def call(db, owner, rid, name, args=None):
    out = run_tool(db, owner, rid, name, args or {})
    assert len(json.dumps(out)) <= 12000
    return out


def test_specs_cover_every_tool():
    names = {s.name for s in TOOL_SPECS}
    assert names == {"get_run_overview", "get_kpis", "get_quality_report", "get_segment_breakdown", "get_trend",
                     "get_model_summary", "get_forecast", "run_whatif", "suggest_changes"}
    assert all(s.parameters["type"] == "object" for s in TOOL_SPECS)


def test_run_overview(db, real):
    owner, rid = real
    out = call(db, owner, rid, "get_run_overview")
    assert out["cite"] == "run" and out["rows"] > 0 and out["columns"] > 0
    assert {"kpis", "segments", "trends", "whatif"} <= set(out["modules_available"])
    assert out["features_run"] and out["niches"]


def test_get_kpis_has_cite_per_kpi(db, real):
    owner, rid = real
    out = call(db, owner, rid, "get_kpis")
    assert out["kpis"], "the sales sample should produce KPIs"
    for kpi in out["kpis"]:
        assert kpi["cite"] == f"kpi:{kpi['id']}"
        assert "label" in kpi and "status" in kpi
    ok = [k for k in out["kpis"] if k["status"] == "ok"]
    assert ok and all("value" in k for k in ok)
    assert all(len(k.get("recent", [])) <= 6 for k in out["kpis"])


def test_segment_breakdown_known_and_unknown_dimension(db, real):
    owner, rid = real
    charts = get_results(db, owner, rid)["segments"]["charts"]
    assert charts
    measure = get_results(db, owner, rid)["segments"]["summary"]["measure"]
    dim = charts[0]["id"][len("seg_"):-len(f"_{measure}")]
    out = call(db, owner, rid, "get_segment_breakdown", {"dimension": dim.upper()})
    assert out["cite"] == f"chart:segments:{charts[0]['id']}"
    assert out["groups"] and set(out["groups"][0]) == {"label", "value"} and len(out["groups"]) <= 20
    bad = call(db, owner, rid, "get_segment_breakdown", {"dimension": "no_such_dimension"})
    assert bad["error"] == "unknown_dimension" and dim in bad["available_dimensions"]
    other = call(db, owner, rid, "get_segment_breakdown", {"dimension": dim, "metric": "nonsense"})
    assert other["error"] == "unknown_metric" and measure in other["available_metrics"]


def test_trend_by_label_case_insensitive(db, real):
    owner, rid = real
    kpis = [k for k in get_results(db, owner, rid)["kpis"]["kpis"] if k.get("sparkline")]
    assert kpis, "the sales sample should produce a KPI with a trend"
    kpi = kpis[0]
    out = call(db, owner, rid, "get_trend", {"metric": kpi["label"].upper()})
    assert out["cite"] == f"kpi:{kpi['id']}" and out["series"][-1]["value"] == kpi["sparkline"][-1]
    assert len(out["series"]) <= 36
    by_id = call(db, owner, rid, "get_trend", {"metric": kpi["id"]})
    assert by_id["series"] == out["series"]
    bad = call(db, owner, rid, "get_trend", {"metric": "nothing like this"})
    assert bad["error"] == "unknown_metric" and kpi["label"] in bad["available_metrics"]


def test_trend_from_trend_chart(db, real):
    owner, rid = real
    chart = get_results(db, owner, rid)["trends"]["charts"][0]
    out = call(db, owner, rid, "get_trend", {"metric": chart["id"]})
    assert out["cite"].startswith("chart:trends:") or out["cite"].startswith("kpi:")
    assert out["series"]


def test_quality_report_missing_module_and_present_module(db, real):
    owner, rid = real
    db.execute(delete(RunResult).where(RunResult.run_id == uuid.UUID(rid), RunResult.module == "quality"))
    db.commit()
    out = call(db, owner, rid, "get_quality_report")
    assert out["available"] is False and out["reason"] == "Data quality was not run for this analysis"
    _put(db, rid, "quality", {
        "before": {"overall": 70.0, "dimensions": {"completeness": 60.0}, "row_count": 10, "col_count": 3,
                   "issues": [{"column": f"c{i}", "issue": "missing", "count": i, "pct": float(i)} for i in range(15)]},
        "after": {"overall": 90.0, "dimensions": {"completeness": 100.0}, "issues": [], "row_count": 10, "col_count": 3},
        "delta": 20.0})
    _put(db, rid, "cleaning", {"rows_before": 10, "rows_after": 9, "cols_before": 3, "cols_after": 3,
                               "summary": {"impute_median": 4}})
    out = call(db, owner, rid, "get_quality_report")
    assert out["cite"] == "quality" and out["delta"] == 20.0 and out["after"]["overall"] == 90.0
    assert out["cleaning"] == {"rows_before": 10, "rows_after": 9, "actions_by_type": {"impute_median": 4}}
    _put(db, rid, "quality", {"before": out["before"] | {"issues": [{"column": f"c{i}", "issue": "missing", "count": i,
                                                                    "pct": float(i)} for i in range(15)]},
                              "after": None, "delta": None})
    out = call(db, owner, rid, "get_quality_report")
    assert len(out["top_issues"]) == 10 and out["top_issues"][0]["pct"] == 14.0 and out["after"] is None


def test_missing_module_is_unavailable(db, real):
    owner, rid = real
    for tool, label in (("get_model_summary", "Prediction"), ("get_forecast", "Forecast")):
        assert call(db, owner, rid, tool) == {"available": False,
                                              "reason": f"{label} was not run for this analysis"}
    _put(db, rid, "forecast", {"status": "unavailable", "reason": "Needs a date column"})
    assert call(db, owner, rid, "get_forecast") == {"available": False, "reason": "Needs a date column"}


def _prediction_payload():
    metrics = lambda r2, mae: {"r2": {"mean": r2, "std": 0.02}, "mae": {"mean": mae, "std": 1.0}}  # noqa: E731
    return {
        "target": "revenue", "task": "regression", "primary_metric": "r2", "best_model": "random_forest",
        "model_in_use": "random_forest", "baseline_model": "baseline", "weak_model": False,
        "suspiciously_good": False, "leakage_warning": None, "validation": {"kind": "kfold", "reason": "default"},
        "leaderboard": [{"model": "baseline", "metrics": metrics(0.0, 50.0)},
                        {"model": "random_forest", "metrics": metrics(0.8, 20.0)}],
        "importance": [{"feature": f"f{i}", "share": 0.1} for i in range(12)],
        "fit_summary": {"fit": "good", "gap": 0.02},
        "interval": {"level": 0.9, "coverage": 0.91, "example_estimate": 100.0, "example_low": 80.0,
                     "example_high": 120.0},
        "holdout_points": [{"actual": 1.0, "predicted": 2.0}], "learning_curve": {"sizes": [1, 2]},
        "contains_points": True,
        "charts": [{"id": "pred", "type": "scatter", "contains_points": True, "data": [{"x": 1, "y": 2}]}],
        "feature_schema": {"inputs": []},
    }


def test_model_summary_has_no_points(db, real):
    owner, rid = real
    _put(db, rid, "prediction", _prediction_payload())
    out = call(db, owner, rid, "get_model_summary")
    text = json.dumps(out)
    for leaked in ("holdout_points", "learning_curve", '"points"', '"actual"'):
        assert leaked not in text
    assert out["cite"] == "model:prediction" and out["target"] == "revenue"
    assert out["score"] == {"metric": "r2", "model": {"mean": 0.8, "std": 0.02},
                            "simple_guess": {"mean": 0.0, "std": 0.02}}
    assert out["error_mae"]["model"]["mean"] == 20.0
    assert len(out["top_drivers"]) == 8 and out["interval"]["coverage"] == 0.91
    assert out["weak_model"] is False and out["fit"]["fit"] == "good"


def test_forecast_tool(db, real):
    owner, rid = real
    _put(db, rid, "forecast", {
        "metric": "revenue", "metric_label": "Revenue", "unit": "currency", "granularity": "month", "horizon": 2,
        "model_selected": "AutoETS", "seasonal": False, "holdout": {"periods": 3, "mae": 5.0}, "holdout_note": "n",
        "history": [{"label": "2024-01", "value": 1.0}] * 50,
        "forecast": [{"label": "2024-02", "value": 2.0, "lo80": 1, "hi80": 3, "lo95": 0, "hi95": 4}] * 2,
        "chart": {"id": "f", "contains_points": False, "data": []}})
    out = call(db, owner, rid, "get_forecast")
    assert out["cite"] == "forecast" and out["model_selected"] == "AutoETS" and len(out["forecast"]) == 2
    assert "history" not in out and out["holdout"]["mae"] == 5.0


def test_run_whatif_in_range_and_out_of_range_returns_error_dict(db, real):
    owner, rid = real
    config = get_results(db, owner, rid)["whatif"]
    driver = config["drivers"][0]
    ok = call(db, owner, rid, "run_whatif", {"inputs": [{"driver": driver["name"], "value": str(driver["baseline"])}]})
    assert ok["cite"] == "whatif" and "output" in ok
    bad = call(db, owner, rid, "run_whatif", {"inputs": [{"driver": driver["name"], "value": str(driver["max"] + 1000)}]})
    assert bad["error"] == "out_of_range" and bad["message"]
    unknown = call(db, owner, rid, "run_whatif", {"inputs": [{"driver": "not_a_driver", "value": "1"}]})
    assert unknown["error"] == "unknown_driver"


def test_suggest_changes_without_a_model_is_an_error_dict(db, real):
    owner, rid = real
    out = call(db, owner, rid, "suggest_changes", {"goal": {"change_pct": 10}})
    assert out["error"] == "counterfactual_unavailable"


def test_unknown_tool_and_bad_args(db, real):
    owner, rid = real
    unknown = call(db, owner, rid, "drop_tables")
    assert unknown["error"] == "unknown_tool"
    assert "Available tools: get_run_overview, get_kpis," in unknown["message"]
    for name, args in (("get_trend", {}), ("get_trend", {"metric": 5}), ("get_segment_breakdown", {"dimension": None}),
                       ("run_whatif", {"inputs": "lots"}), ("run_whatif", {}), ("suggest_changes", {"goal": [1]})):
        out = call(db, owner, rid, name, args)
        assert out["error"] == "invalid_arguments" and out["message"], (name, args)
    assert call(db, owner, rid, "get_kpis", None)["kpis"]
    assert run_tool(db, owner, rid, "get_trend", None)["error"] == "invalid_arguments"
    assert run_tool(db, owner, rid, "get_trend", ["x"])["error"] == "invalid_arguments"


def test_goal_with_unknown_shape_is_an_error_dict(db, real):
    owner, rid = real
    out = call(db, owner, rid, "suggest_changes", {"goal": {"nonsense": 1}})
    assert "error" in out


def test_other_users_run_returns_error_not_data(client, db, real):
    _, rid = real
    make_dataset(client, "intruder@x.com")
    intruder = _owner(db, "intruder@x.com")
    for name, args in (("get_run_overview", {}), ("get_kpis", {}), ("get_trend", {"metric": "x"}),
                       ("run_whatif", {"inputs": []}), ("suggest_changes", {"goal": {"change_pct": 5}})):
        out = run_tool(db, intruder, rid, name, args)
        assert out["error"] == "not_found", name
        assert "kpis" not in out and "output" not in out


def test_wide_results_are_capped(db, real):
    owner, rid = real
    kpis = [{"id": f"k{i}", "label": f"KPI {i}", "unit": "none", "direction": "neutral", "status": "ok",
             "value": float(i), "sparkline": [1.0] * 12, "period_labels": [f"p{j}" for j in range(12)]}
            for i in range(200)]
    _put(db, rid, "kpis", {"kpis": kpis, "granularity": "month"})
    out = call(db, owner, rid, "get_kpis")
    assert out["truncated"] is True and 0 < len(out["kpis"]) < 200


def _walk(node):
    yield node
    if isinstance(node, dict):
        for v in node.values():
            yield from _walk(v)
    elif isinstance(node, list):
        for v in node:
            yield from _walk(v)


def test_every_declared_object_schema_has_properties():
    for spec in TOOL_SPECS:
        for node in _walk(spec.parameters):
            if isinstance(node, dict) and node.get("type") == "object" and spec.parameters["properties"]:
                assert node.get("properties"), spec.name


def test_whatif_and_goal_have_declared_shapes():
    specs = {s.name: s.parameters for s in TOOL_SPECS}
    goal = specs["suggest_changes"]["properties"]["goal"]
    assert goal["properties"]["target_class"]["type"] == "string"
    assert goal["properties"]["change_pct"]["type"] == "number" and not goal.get("required")
    inputs = specs["run_whatif"]["properties"]["inputs"]
    assert inputs["type"] == "array" and set(inputs["items"]["properties"]) == {"driver", "value"}


def test_run_whatif_pairs_convert_numeric_strings_and_reject_bad_numbers(db, real):
    owner, rid = real
    driver = get_results(db, owner, rid)["whatif"]["drivers"][0]
    args = {"inputs": [{"driver": driver["name"], "value": f"{driver['baseline']}"}]}
    assert call(db, owner, rid, "run_whatif", args)["cite"] == "whatif"
    bad = call(db, owner, rid, "run_whatif", {"inputs": [{"driver": driver["name"], "value": "lots"}]})
    assert bad["error"] == "invalid_value"
    assert call(db, owner, rid, "run_whatif", {"inputs": [{"driver": driver["name"]}]})["error"] == "invalid_arguments"


def test_cite_labels_are_business_labels(db, real):
    owner, rid = real
    assert call(db, owner, rid, "get_run_overview")["cite_label"] == "Run overview"
    kpi = call(db, owner, rid, "get_kpis")["kpis"][0]
    assert kpi["cite_label"] == kpi["label"]
    assert call(db, owner, rid, "get_quality_report").get("cite_label", "Data quality") == "Data quality"


def test_scatter_charts_are_skipped_by_segments_and_trends(db, real):
    owner, rid = real
    _put(db, rid, "segments", {"summary": {"measure": "revenue"}, "charts": [
        {"id": "seg_region_revenue", "title": "R", "contains_points": True, "data": [{"label": "a", "value": 1}]}]})
    _put(db, rid, "trends", {"summary": {"granularity": "month"}, "charts": [
        {"id": "t1", "title": "T", "contains_points": True, "series": [{"key": "y", "label": "Revenue"}],
         "data": [{"x": "2024-01", "y": 1}]}]})
    from app.chat import tool_impl
    ctx = tool_impl.ToolContext(db, owner, rid)
    assert not [c for c in tool_impl._segment_candidates(ctx) if c["cite"].startswith("chart:")]
    assert not [c for c in tool_impl._trend_candidates(ctx) if c["cite"].startswith("chart:")]
