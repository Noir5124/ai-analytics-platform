"""Forecast stage: auto-selected statistical model (ETS / ARIMA / Theta) on one metric's per-period history, with 80%/95%
bands and an honest holdout error. Reuses the KPI time axis; the partial last period is never fitted."""
import ast
import logging
import warnings

import numpy as np
import pandas as pd
from statsforecast.models import AutoARIMA, AutoETS, AutoTheta
from threadpoolctl import threadpool_limits

from app.charts.spec import ChartSpec, clean, make_spec
from app.kpis.formula import Formula, is_pure_count, parse_formula
from app.kpis.templates import KpiDef, load_kpis
from app.kpis.timeaxis import FREQ, excluded_dates, period_label, period_series, resolve_time_axis
from app.niches.roles import ADDITIVE_ROLES, ROLES
from app.pipeline.analytics.common import aggregation, aggregation_phrase, numeric_columns, unit_for
from app.pipeline.stages import StageContext, StageResult, cleaning_warnings

MIN_PERIODS = 12
SEASON = {"week": 52, "month": 12, "quarter": 4}
DEFAULT_HORIZON = 3
MAX_GAP_SHARE = 0.10
HOLDOUT_SHARE = 0.2
FLAT = "The history is flat, so there is nothing to forecast"
INSUFFICIENT = f"Needs at least {MIN_PERIODS} periods of history"
_NON_NEGATIVE_UNITS = frozenset({"count", "hours", "days", "km", "kg"})


logger = logging.getLogger(__name__)


class ForecastError(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def _next_labels(last_label: str, granularity: str, count: int) -> list[str]:
    last = pd.Period(last_label.replace("-Q", "Q") if granularity == "quarter" else last_label, freq=FREQ[granularity])
    return [period_label(last + i, granularity) for i in range(1, count + 1)]


def _models(seasonal_periods: int | None) -> dict:
    """Candidate statistical models. Seasonal variants are offered only with two full cycles of history; ETS is then
    forced to carry an additive seasonal term so it is a genuinely different candidate from the plain one."""
    models = {"ets": AutoETS(season_length=1), "arima": AutoARIMA(season_length=1), "theta": AutoTheta(season_length=1)}
    if seasonal_periods:
        models["seasonal_ets"] = AutoETS(season_length=seasonal_periods, model="ZZA")
        models["seasonal_arima"] = AutoARIMA(season_length=seasonal_periods)
        models["seasonal_theta"] = AutoTheta(season_length=seasonal_periods)
    return models


def _run(model, values: np.ndarray, horizon: int) -> dict[str, np.ndarray]:
    """Point forecast and 80%/95% bounds from one model (single-threaded, no warnings leaking into the output)."""
    with threadpool_limits(limits=1), warnings.catch_warnings():
        warnings.simplefilter("ignore")
        out = model.forecast(y=values, h=horizon, level=[80, 95])
    return {k: np.asarray(v, dtype=float) for k, v in out.items()}


def _bands(out: dict[str, np.ndarray]) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    """(point, bands) with each band widened to contain the point so lo95 <= lo80 <= value <= hi80 <= hi95 holds."""
    point = out["mean"]
    lo80, hi80 = np.minimum(out["lo-80"], point), np.maximum(out["hi-80"], point)
    return point, {"lo95": np.minimum(out["lo-95"], lo80), "lo80": lo80, "hi80": hi80,
                   "hi95": np.maximum(out["hi-95"], hi80)}


def forecast_series(periods: list[dict], granularity: str, horizon: int, non_negative: bool) -> dict:
    """Forecast `horizon` periods past `periods` ([{label, value}], complete and contiguous, oldest first).

    Fits ETS, ARIMA and Theta (plus seasonal variants when the history before the holdout has two full cycles), scores each on the same
    held-out final periods and forecasts with the one that has the lowest holdout error.

    Returns {history, forecast: [{label, value, lo80, hi80, lo95, hi95}], seasonal, holdout: {periods, mae, mape?},
    model, model_selected, candidates: [{model, holdout_mae}]}. Raises ForecastError(reason) when the history is too
    short or flat."""
    n = len(periods)
    if n < MIN_PERIODS:
        raise ForecastError(INSUFFICIENT)
    values = np.array([p["value"] for p in periods], dtype=float)
    if np.ptp(values) <= 1e-12 * max(1.0, float(np.abs(values).max())):
        raise ForecastError(FLAT)
    season = SEASON[granularity]
    held = max(1, min(horizon, int(HOLDOUT_SHARE * n)))
    # seasonal models need two full cycles in what they are fitted on, and the holdout fit has `held` periods less
    seasonal_periods = season if n - held >= 2 * season else None
    actual = values[-held:]
    scored = []
    for name, model in _models(seasonal_periods).items():
        try:
            predicted = _run(model, values[:-held], held)["mean"]
        except Exception as exc:  # one model failing to fit must not fail the forecast
            logger.warning("forecast candidate %s failed: %s", name, type(exc).__name__)
            continue
        if non_negative:
            predicted = np.clip(predicted, 0, None)
        if np.all(np.isfinite(predicted)):
            scored.append((float(np.mean(np.abs(actual - predicted))), name, predicted))
    if not scored:
        raise ForecastError("No forecasting model could be fitted to this history")
    mae, selected, predicted = min(scored, key=lambda t: t[0])  # ties keep candidate order (simplest first)
    holdout: dict = {"periods": held, "mae": mae}
    if np.all(actual != 0):
        holdout["mape"] = float(np.mean(np.abs((actual - predicted) / actual)) * 100)

    point, bands = _bands(_run(_models(seasonal_periods)[selected], values, horizon))
    if non_negative:
        point = np.clip(point, 0, None)
        bands = {k: np.clip(v, 0, None) for k, v in bands.items()}
    labels = _next_labels(periods[-1]["label"], granularity, horizon)
    forecast = [
        {"label": labels[i], "value": float(point[i]), **{k: float(v[i]) for k, v in bands.items()}}
        for i in range(horizon)
    ]
    return {
        "history": [{"label": p["label"], "value": float(p["value"])} for p in periods],
        "forecast": forecast, "seasonal": selected.startswith("seasonal_"),
        "seasonal_considered": seasonal_periods is not None, "holdout": holdout,
        "model": selected, "model_selected": selected,
        "holdout_note": f"Model chosen as the best of {len(scored)} on the last {held} periods",
        "candidates": [{"model": name, "holdout_mae": m} for m, name, _ in scored],
    }


# --- stage: choosing the metric and its history -----------------------------------------------------------------

def _is_additive_sum(formula: Formula) -> bool:
    body = formula.tree.body
    return (isinstance(body, ast.Call) and isinstance(body.func, ast.Name) and body.func.id == "sum"
            and not body.keywords and len(body.args) == 1 and isinstance(body.args[0], ast.Name)
            and body.args[0].id in ADDITIVE_ROLES)


def _kpi_non_negative(kpi: KpiDef) -> bool:
    """Counts and physical units cannot go below zero; currency only when every role it sums is non-negative
    (so profit, which can be a loss, is not clipped)."""
    if is_pure_count(kpi.parsed) or kpi.unit in _NON_NEGATIVE_UNITS:
        return True
    return kpi.unit == "currency" and all(ROLES[r].non_negative for r in kpi.parsed.roles)


def _kpi_metric(kpi: KpiDef, df: pd.DataFrame, columns: dict) -> dict:
    role_columns = {r: next(n for n, c in columns.items() if c.get("role") == r and n in df.columns)
                    for r in kpi.parsed.roles}
    return {"metric": kpi.id, "label": kpi.label, "unit": kpi.unit, "formula": kpi.parsed,
            "role_columns": role_columns, "non_negative": _kpi_non_negative(kpi)}


def _column_metric(name: str, columns: dict) -> dict:
    info = columns[name]
    spec = ROLES.get(info.get("role") or "")
    return {"metric": name, "label": aggregation_phrase(name, info), "unit": unit_for(info) or "none",
            "formula": parse_formula(f"{aggregation(info)}(v)"), "role_columns": {"v": name},
            "non_negative": bool(spec and spec.non_negative)}


def _choose_metric(df: pd.DataFrame, ctx: StageContext) -> dict | None:
    """Explicit option first (KPI id, then column); else the first ok KPI that is a pure additive sum or a count;
    else the first additive measure column. Raises ForecastError for an unknown or unavailable explicit metric."""
    from app.kpis.engine import compute_kpis  # lazy: the engine imports app.niches, which imports app.pipeline

    kpis = {k.id: k for k in load_kpis(ctx.niches)}
    statuses = {k["id"]: k for k in compute_kpis(df, ctx.columns, ctx.niches, resolve_time_axis(df, ctx.columns),
                                                 ctx.impute_counts)}
    requested = (ctx.options.get("forecast") or {}).get("metric")
    if requested is not None:
        if requested in kpis:
            if statuses[requested]["status"] != "ok":
                reason = statuses[requested].get("reason", "not computable")
                raise ForecastError(f"{kpis[requested].label} is not available: {reason}")
            return _kpi_metric(kpis[requested], df, ctx.columns)
        if requested in numeric_columns(df, ctx.columns):
            return _column_metric(requested, ctx.columns)
        raise ForecastError(f"Unknown metric {requested}")
    for kpi_id, kpi in kpis.items():
        if statuses[kpi_id]["status"] == "ok" and (_is_additive_sum(kpi.parsed) or is_pure_count(kpi.parsed)):
            return _kpi_metric(kpi, df, ctx.columns)
    for name in numeric_columns(df, ctx.columns):
        if ctx.columns[name].get("role") in ADDITIVE_ROLES:
            return _column_metric(name, ctx.columns)
    return None


def _history(df: pd.DataFrame, time_col: str, metric: dict) -> tuple[list[dict], dict]:
    """Complete, contiguous periods of the metric (gaps up to 10% interpolated) plus a report of what was done."""
    series = period_series(df, time_col, metric["formula"], metric["role_columns"], max_periods=None)
    if series is None:
        raise ForecastError("No periods with enough data to forecast from")
    if series["skipped_last_period"]:
        raise ForecastError("The most recent period has too little data to forecast from")
    keys, rows = list(series["period_keys"]), list(series["periods"])
    if series["last_point_partial"]:
        keys, rows = keys[:-1], rows[:-1]  # a partial period would drag the forecast down
    if len(rows) < MIN_PERIODS:
        raise ForecastError(INSUFFICIENT)
    granularity = series["granularity"]
    full = [keys[0] + i for i in range((keys[-1] - keys[0]).n + 1)]
    if len(full) - len(keys) > MAX_GAP_SHARE * len(full):
        raise ForecastError("Too many gaps in the history")
    observed = pd.Series([r["value"] for r in rows], index=[k.ordinal for k in keys], dtype=float)
    filled = observed.reindex([p.ordinal for p in full]).interpolate(method="linear")
    interpolated = [period_label(p, granularity) for p in full if p.ordinal not in observed.index]
    periods = [{"label": period_label(p, granularity), "value": float(v)} for p, v in zip(full, filled)]
    return periods, {"interpolated_periods": interpolated,
                     "partial_period_excluded": bool(series["last_period_partial"])}


def _chart(metric: dict, granularity: str, result: dict) -> ChartSpec:
    """ChartSpec `line`, one row per period (`x` = label). History rows carry `history`; forecast rows carry
    `forecast`, `lo80`, `hi80`, `lo95`, `hi95`. The last history row also carries `forecast` (= its value, bands
    equal to it) so the lines join. `series` lists history and forecast only; the bands are annotations
    `{type: "forecast_band", level: 80|95, lower: "lo80", upper: "hi80"}` naming the row keys, and
    `{type: "forecast_start", label}` names the first forecast period."""
    hist, fc = result["history"], result["forecast"]
    data = [{"x": p["label"], "history": p["value"]} for p in hist]
    last = hist[-1]["value"]
    data[-1].update(forecast=last, lo80=last, hi80=last, lo95=last, hi95=last)
    data += [{"x": f["label"], "forecast": f["value"], **{k: f[k] for k in ("lo80", "hi80", "lo95", "hi95")}}
             for f in fc]
    return make_spec(
        "forecast_main", "line", f"{metric['label']}: forecast", x="x", unit=metric["unit"], data=data,
        subtitle=f"Per {granularity}; shaded bands are 80% and 95% ranges",
        series=[{"key": "history", "label": "History"}, {"key": "forecast", "label": "Forecast"}],
        annotations=[{"type": "forecast_start", "label": fc[0]["label"]},
                     {"type": "forecast_band", "level": 80, "lower": "lo80", "upper": "hi80"},
                     {"type": "forecast_band", "level": 95, "lower": "lo95", "upper": "hi95"}])


def _unavailable(reason: str, ctx: StageContext) -> StageResult:
    return StageResult(payload={"status": "unavailable", "reason": reason}, warnings=cleaning_warnings(ctx))


def forecast_stage(df: pd.DataFrame, ctx: StageContext) -> StageResult:
    horizon = (ctx.options.get("forecast") or {}).get("horizon", DEFAULT_HORIZON)
    time_col, granularity = resolve_time_axis(df, ctx.columns)
    if time_col is None:
        return _unavailable("Needs a date column", ctx)
    try:
        metric = _choose_metric(df, ctx)
        if metric is None:
            return _unavailable("No metric to forecast", ctx)
        periods, report = _history(df, time_col, metric)
        result = forecast_series(periods, granularity, horizon, metric["non_negative"])
    except ForecastError as exc:
        return _unavailable(exc.reason, ctx)
    payload = {
        "metric": metric["metric"], "metric_label": metric["label"], "unit": metric["unit"],
        "granularity": granularity, "time_column": time_col, "horizon": horizon, **result, **report,
        "excluded_dates": excluded_dates(df, ctx.columns), "chart": _chart(metric, granularity, result),
    }
    return StageResult(payload=clean(payload), warnings=cleaning_warnings(ctx))
