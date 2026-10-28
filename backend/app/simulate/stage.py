"""What-if setup stage: publishes the simulator's configuration (drivers, ranges, baselines). It trains and computes
nothing itself; the simulate endpoint does the scoring from the stored model or cleaned file."""
import pandas as pd

from app.pipeline.stages import StageContext, StageResult, cleaning_warnings
from app.simulate import formula_whatif, model_whatif


def _unavailable(reason: str, ctx: StageContext) -> StageResult:
    return StageResult(payload={"status": "unavailable", "reason": reason}, warnings=cleaning_warnings(ctx))


def whatif_stage(df: pd.DataFrame, ctx: StageContext) -> StageResult:
    prediction = ctx.results.get("prediction")
    if prediction is not None:
        return StageResult(payload=model_whatif.build_config(prediction), warnings=cleaning_warnings(ctx))
    kpis = ctx.results.get("kpis")
    if kpis is None:
        return _unavailable("The what-if simulator needs a prediction model or computed KPIs, and neither is available.", ctx)
    config = formula_whatif.build_config(kpis, ctx.columns, df)
    if config is None:
        return _unavailable("No available KPI is built from a quantity that can be adjusted (such as revenue or cost).", ctx)
    if "prediction" in ctx.options:  # prediction was selected but produced no model
        config["warning"] = "Prediction didn't produce a model — showing KPI-based what-if instead"
    return StageResult(payload=config, warnings=cleaning_warnings(ctx))
