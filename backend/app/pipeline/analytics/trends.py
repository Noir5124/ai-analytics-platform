import pandas as pd

from app.charts.recommend import chart_for_time_series
from app.charts.spec import clean
from app.core.rules import MIN_GROUP_ROWS
from app.kpis.timeaxis import (
    FREQ, PARTIAL_THRESHOLD, coverage_fraction, excluded_dates, parse_times, period_label, resolve_time_axis,
)
from app.pipeline.analytics.common import aggregation, aggregation_phrase, numeric_columns, primary_measure, unit_for
from app.pipeline.stages import StageContext, StageResult, cleaning_warnings

MAX_MEASURES = 6
MAX_PERIODS = 60
SEASONALITY_MIN_DAYS = 2 * 365


def _seasonality(values: pd.Series, times: pd.Series, how: str, measure: str) -> dict | None:
    """Month-of-year index (1.0 = average month) from complete calendar months; None without 2+ years of data."""
    if (times.max() - times.min()).days < SEASONALITY_MIN_DAYS:
        return None
    months = times.dt.to_period("M")
    start, end = times.min(), times.max()
    per_month = values.groupby(months).agg(how)
    counts = values.groupby(months).count()
    complete = [p for p in per_month.index if counts[p] > 0 and coverage_fraction(p, start, end) >= 1.0]
    if not complete:
        return None
    by_moy = per_month[complete].groupby([p.month for p in complete]).mean()
    if len(by_moy) < 12 or by_moy.mean() == 0:
        return None
    index = by_moy / by_moy.mean()
    return {"measure": measure, "aggregation": how,
            "index": [{"month": int(m), "index": float(v)} for m, v in index.items()]}


def trends_stage(df: pd.DataFrame, ctx: StageContext) -> StageResult:
    time_col, gran = resolve_time_axis(df, ctx.columns)
    if time_col is None:
        return StageResult(payload={"charts": [], "summary": {
            "time_column": None, "granularity": None, "reason": "no usable date column",
            "excluded_dates": excluded_dates(df, ctx.columns)}}, warnings=cleaning_warnings(ctx))
    times = parse_times(df, time_col)
    valid = times.notna().to_numpy()
    dated, times = df.loc[valid], times[valid]
    periods = times.dt.to_period(FREQ[gran])
    numeric = numeric_columns(df, ctx.columns)
    primary = primary_measure(df, ctx.columns, numeric)
    measures = ([primary] if primary else []) + [c for c in numeric if c != primary]
    shown = sorted(periods.unique())[-MAX_PERIODS:]  # the chart axis: the last MAX_PERIODS calendar periods
    total = periods.nunique()
    last, first = shown[-1], shown[0]
    start, end = times.min(), times.max()
    last_partial = coverage_fraction(last, start, end) < PARTIAL_THRESHOLD
    first_partial = coverage_fraction(first, start, end) < PARTIAL_THRESHOLD
    notes = (
        ([{"type": "partial_first_period", "label": period_label(first, gran)}] if first_partial else [])
        + ([{"type": "partial_last_period", "label": period_label(last, gran)}] if last_partial else [])
    )
    charts, seasonality, last_drawn = [], None, False
    for name in measures[:MAX_MEASURES]:
        info, how = ctx.columns[name], aggregation(ctx.columns[name])
        grouped = dated[name].groupby(periods)
        agg = grouped.agg(how)[grouped.count() >= MIN_GROUP_ROWS].dropna().sort_index()  # thin periods are omitted
        agg = agg[agg.index.isin(shown)]
        if agg.empty:
            continue
        labels = [period_label(p, gran) for p in agg.index]
        last_drawn = last_drawn or period_label(last, gran) in labels
        in_chart = [n for n in notes if n["label"] in labels] or None
        charts.append(chart_for_time_series(
            f"trend_{name}", f"{name} over time", labels, [(name, name, [float(v) for v in agg])],
            subtitle=f"{aggregation_phrase(name, info)} per {gran}", unit=unit_for(info), annotations=in_chart))
        if name == primary:
            seasonality = _seasonality(dated[name], times, how, name)
    summary = {"time_column": time_col, "granularity": gran, "first_period": period_label(first, gran),
               "last_period": period_label(last, gran), "first_period_partial": first_partial,
               "last_period_partial": last_partial, "last_point_partial": last_partial and last_drawn,
               "total_periods": total, "truncated": total > len(shown),
               "excluded_dates": excluded_dates(df, ctx.columns)}
    if seasonality:
        summary["seasonality"] = seasonality
    return StageResult(payload=clean({"charts": charts, "summary": summary}), warnings=cleaning_warnings(ctx))
