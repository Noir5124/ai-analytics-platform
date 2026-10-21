import pandas as pd

from app.charts.recommend import chart_for_category_metric, chart_for_part_to_whole
from app.charts.spec import clean
from app.pipeline.analytics.common import (
    MIN_GROUP_ROWS, aggregation, aggregation_phrase, category_labels, dimension_columns, numeric_columns,
    primary_measure, unit_for,
)
from app.pipeline.stages import StageContext, StageResult, cleaning_warnings

OTHER = "Other"


def group_metric(df: pd.DataFrame, dimension: str, measure: str, how: str) -> pd.DataFrame:
    """value and row count of `measure` per category of `dimension`; groups with no measured value are dropped."""
    grouped = df[measure].groupby(category_labels(df[dimension]))
    out = pd.DataFrame({"value": grouped.agg(how), "n": grouped.count()})
    return out[(out["n"] > 0) & out["value"].notna()]


def fold_small_groups(grouped: pd.DataFrame, how: str) -> pd.DataFrame:
    """Groups under MIN_GROUP_ROWS rows are merged, together with any category already called "Other", into one
    "Other" row (dropped if that is still too small)."""
    small = grouped["n"] < MIN_GROUP_ROWS
    if not small.any():
        return grouped
    pool = small | (grouped.index == OTHER)
    kept, rest = grouped[~pool], grouped[pool]
    if rest["n"].sum() >= MIN_GROUP_ROWS:
        value = rest["value"].sum() if how == "sum" else (rest["value"] * rest["n"]).sum() / rest["n"].sum()
        kept = pd.concat([kept, pd.DataFrame({"value": [value], "n": [rest["n"].sum()]}, index=[OTHER])])
    return kept


def segments_stage(df: pd.DataFrame, ctx: StageContext) -> StageResult:
    numeric = numeric_columns(df, ctx.columns)
    measure = primary_measure(df, ctx.columns, numeric)
    if measure is None:
        return StageResult(payload={"charts": [], "summary": {"measure": None}}, warnings=cleaning_warnings(ctx))
    info = ctx.columns[measure]
    how, unit = aggregation(info), unit_for(info)
    charts = []
    for dim in dimension_columns(df, ctx.columns):
        grouped = fold_small_groups(group_metric(df, dim, measure, how), how)
        if grouped.empty:
            continue
        labels, values = list(grouped.index), [float(v) for v in grouped["value"]]
        args = (f"seg_{dim}_{measure}", f"{measure} by {dim}", labels, values)
        subtitle = f"{aggregation_phrase(measure, info)} by {dim}"
        if how == "sum":
            chart = chart_for_part_to_whole(*args, subtitle=subtitle, unit=unit)
        else:
            chart = chart_for_category_metric(*args, subtitle=subtitle, unit=unit, agg="mean",
                                              weights=[float(n) for n in grouped["n"]])
        charts.append(chart)
    payload = clean({"charts": charts, "summary": {"measure": measure, "aggregation": how}})
    return StageResult(payload=payload, warnings=cleaning_warnings(ctx))
