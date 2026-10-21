import pandas as pd

from app.charts.recommend import chart_for_ranking
from app.charts.spec import clean
from app.pipeline.analytics.common import (
    MIN_GROUP_ROWS, aggregation, aggregation_phrase, dimension_columns, numeric_columns, primary_measure, unit_for,
)
from app.pipeline.analytics.segments import group_metric
from app.pipeline.stages import StageContext, StageResult, cleaning_warnings

MAX_DIMENSIONS = 4
LIMIT = 10


def top_bottom_stage(df: pd.DataFrame, ctx: StageContext) -> StageResult:
    measure = primary_measure(df, ctx.columns, numeric_columns(df, ctx.columns))
    if measure is None:
        return StageResult(payload={"charts": [], "summary": {"measure": None}}, warnings=cleaning_warnings(ctx))
    info = ctx.columns[measure]
    how, unit = aggregation(info), unit_for(info)
    charts = []
    for dim in dimension_columns(df, ctx.columns, MAX_DIMENSIONS):
        grouped = group_metric(df, dim, measure, how)
        values = grouped.loc[grouped["n"] >= MIN_GROUP_ROWS, "value"].sort_values(ascending=False, kind="stable")
        k = min(LIMIT, len(values) // 2)  # top and bottom never share a category
        if k < 1:
            continue
        base = f"{aggregation_phrase(measure, info)} by {dim}"
        for kind, part in (("top", values.iloc[:k]), ("bottom", values.iloc[::-1].iloc[:k])):
            word = "highest" if kind == "top" else "lowest"
            charts.append(chart_for_ranking(f"{kind}_{dim}_{measure}", f"{kind.title()} {dim} by {measure}",
                                            list(part.index), [float(v) for v in part], unit=unit,
                                            subtitle=f"{base}, {word} {k}"))
    payload = clean({"charts": charts, "summary": {"measure": measure, "aggregation": how}})
    return StageResult(payload=payload, warnings=cleaning_warnings(ctx))
