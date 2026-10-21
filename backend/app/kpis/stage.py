import pandas as pd

from app.pipeline.stages import StageContext, StageResult, cleaning_warnings


def kpis_stage(df: pd.DataFrame, ctx: StageContext) -> StageResult:
    # Imported here: app.pipeline registers this stage, and the engine imports app.niches (which imports app.pipeline).
    from app.kpis.engine import compute_kpis
    from app.kpis.timeaxis import excluded_dates, resolve_time_axis

    time_axis = resolve_time_axis(df, ctx.columns)
    time_column, granularity = time_axis
    return StageResult(payload={
        "kpis": compute_kpis(df, ctx.columns, ctx.niches, time_axis, ctx.impute_counts),
        "time_column": time_column,
        "granularity": granularity,
        "excluded_dates": excluded_dates(df, ctx.columns),
    }, warnings=cleaning_warnings(ctx))
