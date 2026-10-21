from app.kpis.stage import kpis_stage
from app.pipeline import stages
from app.pipeline.clean import cleaning_stage
from app.pipeline.quality import quality_stage

# Registration order is execution order; quality scores cleaning's output so it must follow it.
stages.PIPELINE.extend([
    ("cleaning", cleaning_stage, "Cleaning", None),
    ("quality", quality_stage, "Data quality", None),
    ("kpis", kpis_stage, "KPIs", "kpis"),
])
