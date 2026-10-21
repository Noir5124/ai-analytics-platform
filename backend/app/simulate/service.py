"""Owner-scoped what-if operations: resolve the run's published config, load the cached model/frame, score."""
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.datasets.models import Dataset, DatasetProfile, effective_columns
from app.datasets.storage import load_decrypted
from app.models.records import get_run_model
from app.models.store import load_pipeline
from app.runs.models import AnalysisRun, RunResult
from app.runs.service import get_owned_run
from app.simulate import formula_whatif, model_whatif
from app.simulate.cache import whatif_cache
from app.simulate.inputs import validate_inputs


def _unavailable(reason: str) -> AppError:
    return AppError("whatif_unavailable", reason, 409)


def resolve(db: Session, owner_id: uuid.UUID, run_id: str) -> tuple[AnalysisRun, dict]:
    """The owned, finished run and its what-if config. 404 for another user's or a deleted run."""
    run = get_owned_run(db, owner_id, run_id)
    if run.status not in ("done", "partial"):
        raise AppError("run_not_finished", "The run has not finished yet.", 409)
    config = db.scalar(select(RunResult.payload).where(RunResult.run_id == run.id, RunResult.module == "whatif"))
    if config is None:
        raise _unavailable("This run has no what-if simulator.")
    if config.get("status") == "unavailable":
        raise _unavailable(config.get("reason") or "The what-if simulator is not available for this run.")
    return run, config


def _model_entry(db: Session, run: AnalysisRun) -> model_whatif.ModelEntry:
    def load():
        record = get_run_model(db, run.id, "supervised")
        if record is None or not record.model_path:  # only ever the run's own row, after the owner check
            raise _unavailable("The trained model for this run is not available.")
        return model_whatif.load_entry(load_pipeline(record.model_path), record)
    return whatif_cache.get_or_load((run.id, "model"), load)


def _formula_entry(db: Session, run: AnalysisRun) -> formula_whatif.FormulaEntry:
    def load():
        ds = db.get(Dataset, run.dataset_id)
        profile = db.get(DatasetProfile, run.dataset_id)
        if not run.cleaned_path or ds is None or profile is None:
            raise _unavailable("The cleaned data for this run is not available.")
        frame = formula_whatif.read_cleaned(load_decrypted(run.cleaned_path))
        return formula_whatif.FormulaEntry(frame, effective_columns(profile), list(ds.niches))
    return whatif_cache.get_or_load((run.id, "formula"), load)


def simulate(db: Session, owner_id: uuid.UUID, run_id: str, inputs: dict) -> dict:
    run, config = resolve(db, owner_id, run_id)
    return run_simulation(db, run, config, inputs)[0]


def run_simulation(db: Session, run: AnalysisRun, config: dict, inputs: dict) -> tuple[dict, dict]:
    """(result, validated inputs) for an already-resolved run."""
    clean, warnings = validate_inputs(config["drivers"], inputs)
    if config["mode"] == "model":
        output, baseline, delta = model_whatif.simulate(_model_entry(db, run), clean)
    else:
        output, baseline, delta = formula_whatif.simulate(_formula_entry(db, run), clean)
    return {"output": output, "baseline_output": baseline, "delta": delta, "warnings": warnings}, clean
