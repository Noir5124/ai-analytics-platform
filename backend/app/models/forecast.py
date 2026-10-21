"""Forecast stage: damped-trend exponential smoothing on one metric's per-period history, with simulated intervals
and an honest holdout error. Reuses the KPI time axis; the partial last period is never fitted."""
import ast
import inspect

import numpy as np
import pandas as pd
from statsmodels.tsa.holtwinters import ExponentialSmoothing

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
REPETITIONS = 1000
SEED = 42
MODEL = "holt_winters_damped"
INSUFFICIENT = f"Needs at least {MIN_PERIODS} periods of history"
_NON_NEGATIVE_UNITS = frozenset({"count", "hours", "days", "km", "kg"})


class ForecastError(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def _next_labels(last_label: str, granularity: str, count: int) -> list[str]:
    last = pd.Period(last_label.replace("-Q", "Q") if granularity == "quarter" else last_label, freq=FREQ[granularity])
    return [period_label(last + i, granularity) for i in range(1, count + 1)]


def _fit(values: np.ndarray, seasonal_periods: int | None):
    """Damped additive trend, additive seasonality when `seasonal_periods`. statsmodels' own initialisation needs two
    full cycles in the data being fitted, which the holdout fit (history minus the holdout) may lack, so seasonal
    fits start from simple known values (first-season level, seasonal shape and year-on-year trend) instead."""
    if seasonal_periods is None:
        model = ExponentialSmoothing(values, trend="add", damped_trend=True, initialization_method="estimated")
    else:
        first = values[:seasonal_periods]
        level = float(first.mean())
        second = values[seasonal_periods:2 * seasonal_periods]
        trend = float((second.mean() - level) / seasonal_periods) if len(second) == seasonal_periods else 0.0
        model = ExponentialSmoothing(
            values, trend="add", damped_trend=True, seasonal="add", seasonal_periods=seasonal_periods,
            initialization_method="known", initial_level=level, initial_trend=trend,
            initial_seasonal=first - level,
        )
    return model.fit(optimized=True)


def _intervals(fit, horizon: int, point: np.ndarray) -> dict[str, np.ndarray]:
    """80% / 95% bounds from simulated future paths; each band is widened to contain the point forecast so the
    ordering lo95 <= lo80 <= value <= hi80 <= hi95 always holds."""
    # statsmodels 0.15 renamed random_state to rng (and deprecated integer seeds); pass a seeded generator either way
    seed_kw = ({"rng": np.random.default_rng(SEED)} if "rng" in inspect.signature(fit.simulate).parameters
               else {"random_state": np.random.RandomState(SEED)})
    paths = np.asarray(fit.simulate(horizon, repetitions=REPETITIONS, error="add", anchor="end", **seed_kw))
    paths = paths.reshape(horizon, -1)
    lo95, lo80, hi80, hi95 = np.quantile(paths, [0.025, 0.10, 0.90, 0.975], axis=1)
    lo80, hi80 = np.minimum(lo80, point), np.maximum(hi80, point)
    return {"lo95": np.minimum(lo95, lo80), "lo80": lo80, "hi80": hi80, "hi95": np.maximum(hi95, hi80)}


def forecast_series(periods: list[dict], granularity: str, horizon: int, non_negative: bool) -> dict:
    """Forecast `horizon` periods past `periods` ([{label, value}], complete and contiguous, oldest first).

    Returns {history, forecast: [{label, value, lo80, hi80, lo95, hi95}], seasonal, holdout: {periods, mae, mape?},
    model}. Raises ForecastError(reason) when the history is too short."""
    n = len(periods)
    if n < MIN_PERIODS:
        raise ForecastError(INSUFFICIENT)
    values = np.array([p["value"] for p in periods], dtype=float)
    season = SEASON[granularity]
    seasonal_periods = season if n >= 2 * season else None

    held = max(1, min(horizon, int(HOLDOUT_SHARE * n)))
    predicted = np.asarray(_fit(values[:-held], seasonal_periods).forecast(held))
    if non_negative:
        predicted = np.clip(predicted, 0, None)
    actual = values[-held:]
    holdout: dict = {"periods": held, "mae": float(np.mean(np.abs(actual - predicted)))}
    if np.all(actual != 0):
        holdout["mape"] = float(np.mean(np.abs((actual - predicted) / actual)) * 100)

    fit = _fit(values, seasonal_periods)
    point = np.asarray(fit.forecast(horizon))
    bands = _intervals(fit, horizon, point)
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
        "forecast": forecast, "seasonal": seasonal_periods is not None, "holdout": holdout, "model": MODEL,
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
