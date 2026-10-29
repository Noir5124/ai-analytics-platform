"""Readers behind the assistant's tools. They only select and reshape stored results; nothing is computed here.
Every result carries a `cite` id the model quotes, e.g. kpi:on_time_rate."""
from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from functools import cached_property

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.datasets.models import Dataset
from app.runs import service as runs
from app.simulate import service as simulate_service

MAX_GROUPS, MAX_POINTS, MAX_ISSUES, MAX_IMPORTANCE, SPARK_POINTS = 20, 36, 10, 8, 6
FEATURE_LABELS = {"kpis": "KPIs", "quality": "Data quality", "segments": "Segments", "trends": "Trends",
                  "prediction": "Prediction", "forecast": "Forecast", "whatif": "What-if"}


@dataclass
class ToolContext:
    db: Session
    owner_id: uuid.UUID
    run_id: str

    @cached_property
    def run(self):
        return runs.get_owned_run(self.db, self.owner_id, self.run_id)

    @cached_property
    def results(self) -> dict[str, dict]:
        return runs.get_results(self.db, self.owner_id, self.run_id)


def error_result(exc: AppError) -> dict:
    out = {"error": exc.code, "message": exc.message}
    if exc.details:
        out["details"] = exc.details
    return out


def _cite_id(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.:-]", "_", text)


def _load(ctx: ToolContext, module: str) -> tuple[dict | None, dict | None]:
    """(payload, None) or (None, the "not available" answer)."""
    payload = ctx.results.get(module)
    label = FEATURE_LABELS.get(module, module)
    if payload is None:
        failed = module in (ctx.run.stage_errors or {})
        verb = "did not complete for" if failed else "was not run for"
        return None, {"available": False, "reason": f"{label} {verb} this analysis"}
    if payload.get("status") == "unavailable":
        return None, {"available": False, "reason": payload.get("reason") or f"{label} is not available"}
    return payload, None


def _pick(source: dict, keys: tuple[str, ...]) -> dict:
    return {k: source[k] for k in keys if source.get(k) is not None}


def get_run_overview(ctx: ToolContext, args: dict) -> dict:
    res = ctx.results
    ds = ctx.db.get(Dataset, ctx.run.dataset_id)
    cleaning = res.get("cleaning") or {}
    scored = (res.get("quality") or {}).get("before") or {}
    out = {
        "cite": "run", "cite_label": "Run overview", "dataset": ds.original_name if ds else None, "niches": list(ds.niches) if ds else [],
        "status": ctx.run.status, "features_run": list(ctx.run.features),
        "rows": cleaning.get("rows_before", scored.get("row_count")),
        "columns": cleaning.get("cols_before", scored.get("col_count")),
        "modules_available": sorted(res),
        "warnings": {m: p["warnings"] for m, p in res.items() if p.get("warnings")},
        "failed_stages": dict(ctx.run.stage_errors or {}),
    }
    if cleaning:
        out["rows_after_cleaning"] = cleaning.get("rows_after")
        out["columns_after_cleaning"] = cleaning.get("cols_after")
    return out


_KPI_KEYS = ("id", "label", "value", "unit", "direction", "status", "reason", "delta", "delta_pct", "delta_periods",
             "imputed_values")


def _kpi_item(kpi: dict) -> dict:
    item = _pick(kpi, _KPI_KEYS)
    item["cite"] = f"kpi:{_cite_id(str(kpi['id']))}"
    item["cite_label"] = str(kpi.get("label") or kpi["id"])
    if kpi.get("sparkline") and kpi.get("period_labels"):
        item["recent"] = [{"period": p, "value": v} for p, v in
                          zip(kpi["period_labels"][-SPARK_POINTS:], kpi["sparkline"][-SPARK_POINTS:])]
    return item


def get_kpis(ctx: ToolContext, args: dict) -> dict:
    payload, missing = _load(ctx, "kpis")
    if missing:
        return missing
    return {"cite": "kpi", "granularity": payload.get("granularity"),
            "kpis": [_kpi_item(k) for k in payload.get("kpis", [])]}


def get_quality_report(ctx: ToolContext, args: dict) -> dict:
    payload, missing = _load(ctx, "quality")
    if missing:
        return missing
    before, after = payload.get("before") or {}, payload.get("after")
    shown = after if after else before
    issues = sorted(shown.get("issues", []), key=lambda i: -i.get("pct", 0))[:MAX_ISSUES]
    out = {"cite": "quality", "cite_label": "Data quality", "before": _pick(before, ("overall", "dimensions")),
           "after": _pick(after, ("overall", "dimensions")) if after else None, "delta": payload.get("delta"),
           "issues_measured": "after cleaning" if after else "before cleaning", "top_issues": issues}
    cleaning = ctx.results.get("cleaning")
    if cleaning:
        out["cleaning"] = {"rows_before": cleaning.get("rows_before"), "rows_after": cleaning.get("rows_after"),
                           "actions_by_type": cleaning.get("summary", {})}
    return out


def _segment_candidates(ctx: ToolContext) -> list[dict]:
    """One entry per breakdown the run holds: the segments charts, then every KPI with a `group`."""
    found = []
    segments = ctx.results.get("segments") or {}
    measure = (segments.get("summary") or {}).get("measure")
    for chart in segments.get("charts", []):
        if chart.get("contains_points"):
            continue  # point-level charts never feed the assistant
        cid, tail = str(chart.get("id", "")), f"_{measure}"
        if measure and cid.startswith("seg_") and cid.endswith(tail) and len(cid) > 4 + len(tail):
            found.append({"dimension": cid[4:-len(tail)], "metric": measure, "unit": chart.get("unit"),
                          "names": {measure.casefold(), cid.casefold(), str(chart.get("title", "")).casefold()},
                          "groups": chart.get("data", []), "cite": f"chart:segments:{_cite_id(cid)}",
                          "cite_label": str(chart.get("title") or measure)})
    for kpi in (ctx.results.get("kpis") or {}).get("kpis", []):
        group = kpi.get("group")
        if group and group.get("by"):
            found.append({"dimension": group["by"], "metric": kpi["label"], "unit": kpi.get("unit"),
                          "names": {str(kpi["id"]).casefold(), kpi["label"].casefold()},
                          "groups": group.get("items", []), "cite": f"kpi:{_cite_id(str(kpi['id']))}",
                          "cite_label": kpi["label"]})
    return found


def get_segment_breakdown(ctx: ToolContext, args: dict) -> dict:
    found = _segment_candidates(ctx)
    if not found:
        return {"available": False, "reason": "Segments was not run for this analysis"}
    wanted = args["dimension"].strip().casefold()
    same_dimension = [c for c in found if str(c["dimension"]).casefold() == wanted]
    if not same_dimension:
        return {"error": "unknown_dimension", "message": f"{args['dimension']} is not a dimension of this analysis.",
                "available_dimensions": sorted({str(c["dimension"]) for c in found})}
    metric = args.get("metric")
    matches = same_dimension if not metric else [c for c in same_dimension if metric.strip().casefold() in c["names"]]
    if not matches:
        return {"error": "unknown_metric", "message": f"{metric} has no breakdown by {args['dimension']}.",
                "available_metrics": [c["metric"] for c in same_dimension]}
    chosen = matches[0]
    out = _pick(chosen, ("dimension", "metric", "unit", "cite", "cite_label"))
    out["groups"] = [_pick(g, ("label", "value")) for g in chosen["groups"][:MAX_GROUPS]]
    others = [c["metric"] for c in same_dimension if c is not chosen]
    if others:
        out["other_metrics_by_dimension"] = others
    return out


def _trend_candidates(ctx: ToolContext) -> list[dict]:
    found = []
    for kpi in (ctx.results.get("kpis") or {}).get("kpis", []):
        if kpi.get("sparkline") and kpi.get("period_labels"):
            found.append({"metric": kpi["label"], "unit": kpi.get("unit"), "cite": f"kpi:{_cite_id(str(kpi['id']))}",
                          "cite_label": kpi["label"], "names": {str(kpi["id"]).casefold(), kpi["label"].casefold()},
                          "series": [{"period": p, "value": v} for p, v in zip(kpi["period_labels"], kpi["sparkline"])],
                          "granularity": kpi.get("granularity"), "last_point_partial": kpi.get("last_point_partial")})
    trends = ctx.results.get("trends") or {}
    gran = (trends.get("summary") or {}).get("granularity")
    for chart in trends.get("charts", []):
        series = chart.get("series") or []
        if not series or chart.get("contains_points"):
            continue
        key, label = series[0]["key"], series[0].get("label", series[0]["key"])
        found.append({"metric": label, "unit": chart.get("unit"), "cite": f"chart:trends:{_cite_id(str(chart['id']))}",
                      "cite_label": str(chart.get("title") or label), "names": {str(chart["id"]).casefold(), str(chart.get("title", "")).casefold(),
                                label.casefold(), str(key).casefold()},
                      "series": [{"period": row.get("x"), "value": row.get(key)} for row in chart.get("data", [])],
                      "granularity": gran})
    return found


def get_trend(ctx: ToolContext, args: dict) -> dict:
    found = _trend_candidates(ctx)
    if not found:
        return {"available": False, "reason": "Trends was not run for this analysis"}
    wanted = args["metric"].strip().casefold()
    chosen = next((c for c in found if wanted in c["names"]), None)
    if chosen is None:
        return {"error": "unknown_metric", "message": f"{args['metric']} has no trend in this analysis.",
                "available_metrics": list(dict.fromkeys(c["metric"] for c in found))}
    out = _pick(chosen, ("metric", "unit", "granularity", "last_point_partial", "cite", "cite_label"))
    out["series"] = chosen["series"][-MAX_POINTS:]
    return out


def _metrics_of(payload: dict, model: str | None) -> dict:
    row = next((r for r in payload.get("leaderboard", []) if r.get("model") == model), {})
    return row.get("metrics", {})


def get_model_summary(ctx: ToolContext, args: dict) -> dict:
    payload, missing = _load(ctx, "prediction")
    if missing:
        return missing
    primary = payload.get("primary_metric")
    in_use = payload.get("model_in_use") or payload.get("best_model")
    best, base = _metrics_of(payload, in_use), _metrics_of(payload, payload.get("baseline_model"))
    out = _pick(payload, ("target", "task", "model_in_use_note", "primary_metric", "diagnostic_metric",
                          "skewed_target", "mae_improvement_vs_baseline", "rows_used", "weak_model",
                          "suspiciously_good", "leakage_warning", "validation", "interval", "prediction_set",
                          "range_unavailable_reason", "tied_with"))
    out.update(cite="model:prediction", cite_label="Prediction model", model_in_use=in_use,
               score={"metric": primary, "model": best.get(primary), "simple_guess": base.get(primary)})
    if payload.get("task") == "regression":
        out["error_mae"] = {"model": best.get("mae"), "simple_guess": base.get("mae")}
    out["fit"] = payload.get("fit_summary")
    out["top_drivers"] = payload.get("importance", [])[:MAX_IMPORTANCE]
    return out


def get_forecast(ctx: ToolContext, args: dict) -> dict:
    payload, missing = _load(ctx, "forecast")
    if missing:
        return missing
    out = _pick(payload, ("metric", "metric_label", "unit", "granularity", "horizon", "model_selected", "seasonal",
                          "holdout", "holdout_note"))
    out["cite"], out["cite_label"] = "forecast", "Forecast"
    out["forecast"] = payload.get("forecast", [])
    return out


def _parse_pairs(drivers: list[dict], pairs: list) -> dict:
    """[{driver, value}] -> {driver: value}; numeric drivers get their value as a number."""
    kinds = {d["name"]: d["kind"] for d in drivers}
    inputs: dict = {}
    for pair in pairs:
        if not isinstance(pair, dict) or not isinstance(pair.get("driver"), str) or "value" not in pair:
            raise AppError("invalid_arguments", "Each input needs a driver and a value.", 400)
        name, value = pair["driver"], pair["value"]
        if kinds.get(name, "categorical") != "categorical" and isinstance(value, str):
            try:
                value = float(value.replace(",", "").strip())
            except ValueError:
                raise AppError("invalid_value", f"{name} must be a number.", 400, {"driver": name}) from None
        inputs[name] = value
    return inputs


def run_whatif(ctx: ToolContext, args: dict) -> dict:
    _run, config = simulate_service.resolve(ctx.db, ctx.owner_id, ctx.run_id)
    inputs = _parse_pairs(config["drivers"], args["inputs"])
    result = simulate_service.simulate(ctx.db, ctx.owner_id, ctx.run_id, inputs)
    return {**result, "cite": "whatif", "cite_label": "What-if"}


def suggest_changes(ctx: ToolContext, args: dict) -> dict:
    result = simulate_service.counterfactual(ctx.db, ctx.owner_id, ctx.run_id, {}, args["goal"])
    return {**result, "cite": "whatif", "cite_label": "What-if"}
