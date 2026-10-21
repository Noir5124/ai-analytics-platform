import pandas as pd

from app.pipeline.stages import StageContext, StageResult


def kpis_stage(df: pd.DataFrame, ctx: StageContext) -> StageResult:
    # Imported here: app.pipeline registers this stage, and the engine imports app.niches (which imports app.pipeline).
    from app.kpis.engine import compute_kpis
    from app.kpis.timeaxis import resolve_time_axis

    time_column, granularity = resolve_time_axis(df, ctx.columns)
    return StageResult(payload={
        "kpis": compute_kpis(df, ctx.columns, ctx.niches),
        "time_column": time_column,
        "granularity": granularity,
    })
