"""Prediction stage: build inputs, guard against leakage, train and honestly evaluate, describe, and hand over the model."""
import pandas as pd

from app.charts.recommend import chart_for_ranking
from app.charts.spec import clean, make_spec
from app.kpis.timeaxis import resolve_time_axis
from app.models.features import PredictionError, build_dataset, imputed_target_mask, usable_rows
from app.models.leakage import derived_exclusions, formula_exclusions, leakage_exclusions
from app.models.store import dump_pipeline
from app.models.train import train_and_select
from app.models.validation import choose_validation
from app.pipeline.stages import StageContext, StageResult, cleaning_warnings

MAX_CATEGORIES = 20


def _feature_schema(X: pd.DataFrame) -> dict:
    inputs = []
    for name in X.columns:
        s = X[name]
        if pd.api.types.is_numeric_dtype(s):
            p5, median, p95 = (float(v) for v in s.quantile([0.05, 0.5, 0.95]))
            inputs.append({"name": str(name), "kind": "numeric", "min": float(s.min()), "max": float(s.max()),
                           "p5": p5, "p95": p95, "median": median})
        else:
            counts = s.value_counts()
            inputs.append({"name": str(name), "kind": "categorical",
                           "categories": [str(c) for c in counts.index[:MAX_CATEGORIES]], "mode": str(counts.index[0])})
    return {"inputs": inputs}


def _charts(result: dict, target: str) -> list[dict]:
    charts = []
    imp = result["importance"]
    if imp:
        charts.append(chart_for_ranking(
            "prediction_importance", f"What drives {target}", [i["feature"] for i in imp],
            [i["share"] * 100 for i in imp], unit="percent",
            subtitle="Share of the model's accuracy each input is responsible for, measured on unseen rows"))
    if result["task"] == "regression":
        charts.append(make_spec(
            "prediction_actual_vs_predicted", "scatter", f"Predicted vs actual {target}",
            subtitle="Unseen rows (a sample of up to 500); closer to the diagonal is better",
            x="actual", y="predicted", series=[{"key": "predicted", "label": "Predicted"}],
            data=[{"x": p["actual"], "y": p["predicted"]} for p in result["holdout_points"]], contains_points=True))
    else:
        cm = result["confusion_matrix"]
        cells = [{"x": f"Predicted {pl}", "y": f"Actual {al}", "value": cm["counts"][i][j]}
                 for i, al in enumerate(cm["labels"]) for j, pl in enumerate(cm["labels"])]
        charts.append(make_spec("prediction_confusion", "heatmap", f"Predicted vs actual {target}",
                                subtitle="Number of unseen rows in each outcome", x="x", y="y",
                                series=[{"key": "value", "label": "Rows"}], data=cells))
    return charts


LEAK_COVERAGE = 0.9  # name inputs, biggest first, until together they account for this share of the importance
LEAK_MIN_SHARE = 0.2  # ... but never an input that accounts for less than this


def _leak_suspects(importance: list[dict]) -> list[str]:
    """The inputs that carry the model: descending importance until the cumulative share reaches LEAK_COVERAGE, each
    with at least LEAK_MIN_SHARE (the top input is always named)."""
    names, total = [], 0.0
    for item in importance:
        if names and (total >= LEAK_COVERAGE or item["share"] < LEAK_MIN_SHARE):
            break
        names.append(item["feature"])
        total += item["share"]
    return names


def _leakage_warning(result: dict) -> dict | None:
    """Set when the score is too good to trust: the inputs doing the work may give the target away."""
    if not result["suspiciously_good"]:
        return None
    return {"features": _leak_suspects(result["importance"]),
            "reason": "This model is almost perfectly accurate, which usually means some inputs give the answer away "
                      "(for example they are part of how the target is calculated). Do not rely on it."}


def _conformal_params(result: dict) -> dict | None:
    """What the what-if simulator needs to turn a prediction into a range (no coverage diagnostics)."""
    found = result.get("interval") or result.get("prediction_set")
    if not found:
        return None
    return {k: found[k] for k in ("level", "kind", "q", "threshold") if k in found}


def prediction_stage(df: pd.DataFrame, ctx: StageContext) -> StageResult:
    target = (ctx.options.get("prediction") or {}).get("target")
    if not target:
        raise PredictionError("No target column was chosen.")
    imputed = imputed_target_mask(df, ctx.raw_df, ctx.columns, target)
    time_column, _ = resolve_time_axis(df, ctx.columns)
    X, y, task, excluded, rows_usable, dropped_imputed = build_dataset(df, ctx.columns, target, time_column, imputed)
    derived = derived_exclusions(ctx.columns, target, list(X.columns))
    X = X.drop(columns=[d["column"] for d in derived])
    calculated = formula_exclusions(X, y, task, target) if not X.empty else []
    X = X.drop(columns=[c["column"] for c in calculated])
    leaks = leakage_exclusions(X, y, task) if not X.empty else []
    excluded = excluded + derived + calculated + leaks
    X = X.drop(columns=[leak["column"] for leak in leaks])
    if X.empty:
        raise PredictionError("Every input column was removed as a leak of the target or derived from it.")

    validation = choose_validation(usable_rows(df, ctx.columns, target, imputed), ctx.columns, task, y)
    # time validation drops rows without a date and orders the rest; do it here so everything below (row counts, the
    # feature schema the what-if sliders use) describes the rows the model was trained on
    X, y, validation, rows_without_time = validation.arrange(X, y)
    rows_usable = int(len(y))
    result, pipeline = train_and_select(X, y, task, validation)
    if validation.kind == "time":
        result["validation"]["rows_without_time"] = rows_without_time
    schema = _feature_schema(X)
    best = next(row for row in result["leaderboard"] if row["model"] == result["best_model"])
    baseline = next(row for row in result["leaderboard"] if row["model"] == result["baseline_model"])
    payload = {
        **result,
        "target": target,
        "excluded_features": excluded,
        "leakage_warning": _leakage_warning(result),
        "rows_usable": rows_usable,
        "rows_dropped_no_date": rows_without_time,
        "rows_dropped_imputed": dropped_imputed,
        "feature_schema": schema,
        "charts": _charts(result, target),
        "contains_points": task == "regression",  # holdout_points are real (actual, predicted) pairs; strip for the LLM
        "model_record": {
            "kind": "supervised", "target": target, "algorithm": result["best_model"],
            "metrics": {"primary_metric": result["primary_metric"], "best": best["metrics"],
                        "baseline": baseline["metrics"], "weak_model": result["weak_model"],
                        "rows_used": result["rows_used"], "task": task,
                        "conformal": _conformal_params(result)},
            "feature_schema": schema,
        },
    }
    return StageResult(payload=clean(payload), warnings=cleaning_warnings(ctx), artifacts={"model": dump_pipeline(pipeline)})
