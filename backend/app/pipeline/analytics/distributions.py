import pandas as pd

from app.charts.recommend import chart_for_distribution
from app.charts.spec import clean
from app.pipeline.analytics.common import numeric_columns, unit_for
from app.pipeline.stages import StageContext, StageResult, cleaning_warnings

MAX_COLUMNS = 12


def _stats(values: pd.Series) -> dict:
    skew = values.skew()
    return {"mean": values.mean(), "median": values.median(), "std": values.std(), "min": values.min(),
            "max": values.max(), "skew": skew if pd.notna(skew) else None}


def distributions_stage(df: pd.DataFrame, ctx: StageContext) -> StageResult:
    charts, summary = [], {}
    for name in numeric_columns(df, ctx.columns)[:MAX_COLUMNS]:
        specs = chart_for_distribution(df[name], f"dist_{name}", name, unit=unit_for(ctx.columns[name]))
        if specs:
            charts += specs
            summary[name] = _stats(df[name].dropna())
    return StageResult(payload=clean({"charts": charts, "summary": summary}), warnings=cleaning_warnings(ctx))

