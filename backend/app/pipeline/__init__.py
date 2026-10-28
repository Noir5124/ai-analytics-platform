from app.kpis.stage import kpis_stage
from app.pipeline import stages
from app.pipeline.analytics.correlations import correlations_stage
from app.pipeline.analytics.distributions import distributions_stage
from app.pipeline.analytics.segments import segments_stage
from app.pipeline.analytics.top_bottom import top_bottom_stage
from app.pipeline.analytics.trends import trends_stage
from app.pipeline.clean import cleaning_stage
from app.pipeline.quality import quality_stage



def prediction_stage(df, ctx):
    # Imported lazily: app.models imports app.pipeline modules, so a top-level import here would be circular.
    from app.models.prediction_stage import prediction_stage as run
    return run(df, ctx)


def forecast_stage(df, ctx):
    from app.models.forecast import forecast_stage as run
    return run(df, ctx)


def whatif_stage(df, ctx):
    from app.simulate.stage import whatif_stage as run
    return run(df, ctx)


# Registration order is execution order; quality scores cleaning's output so it must follow it.
stages.PIPELINE.extend([
    ("cleaning", cleaning_stage, "Cleaning", None),
    ("quality", quality_stage, "Data quality", None),
    ("kpis", kpis_stage, "KPIs", "kpis"),
    ("distributions", distributions_stage, "Distributions", "distributions"),
    ("correlations", correlations_stage, "Correlations", "correlations"),
    ("segments", segments_stage, "Segments", "segments"),
    ("trends", trends_stage, "Trends", "trends"),
    ("top_bottom", top_bottom_stage, "Top and bottom performers", "top_bottom"),
    ("prediction", prediction_stage, "Prediction", "prediction"),
    ("forecast", forecast_stage, "Forecast", "forecast"),
    ("whatif", whatif_stage, "What-if setup", "whatif"),
])
