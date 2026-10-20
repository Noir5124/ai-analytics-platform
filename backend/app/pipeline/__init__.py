from app.pipeline import stages
from app.pipeline.clean import cleaning_stage

# Registration order is execution order; quality must follow cleaning.
stages.PIPELINE.append(("cleaning", cleaning_stage, "Cleaning"))
