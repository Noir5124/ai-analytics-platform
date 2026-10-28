import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.datasets.models import Dataset, DatasetProfile, effective_columns
from app.datasets.service import get_owned, parse_dataset_id
from app.pipeline import stages as pipeline_stages
from app.pipeline.capabilities import compute_capabilities
from app.runs import executor
from app.runs.features import evaluate_features
from app.runs.options import validate_options
from app.runs.models import AnalysisRun, RunResult, utcnow
from app.runs.schemas import FeatureOut, RunOut, RunSummary, StageOut

MAX_LIST = 50
MAX_ACTIVE_RUNS = 3


def _not_found() -> AppError:
    return AppError("not_found", "Run not found.", 404)


def _capabilities(ds: Dataset, profile: DatasetProfile) -> dict:
    """Stored capabilities topped up with any added since the profile was saved (nothing is written back)."""
    return {**profile.capabilities, **compute_capabilities(effective_columns(profile), ds.row_count)}


def dataset_features(db: Session, owner_id: uuid.UUID, dataset_id: uuid.UUID) -> list[FeatureOut]:
    ds = get_owned(db, owner_id, dataset_id)
    profile = db.get(DatasetProfile, ds.id)
    return [FeatureOut(**f) for f in evaluate_features(_capabilities(ds, profile))]


def create_run(
    db: Session, owner_id: uuid.UUID, dataset_id: str, features: list[str], options: dict | None = None
) -> RunOut:
    ds = get_owned(db, owner_id, parse_dataset_id(dataset_id))
    if not features:
        raise AppError("no_features", "Select at least one feature.", 400)
    profile = db.get(DatasetProfile, ds.id)
    state = {f["id"]: f for f in evaluate_features(_capabilities(ds, profile))}
    bad = sorted({f for f in features if f not in state or not (state[f]["available"] and state[f]["supported"])})
    if bad:
        raise AppError("feature_unavailable", "Some features are unavailable.", 400, {"features": bad})
    selected = list(dict.fromkeys(features))
    clean_options = validate_options(options or {}, selected, effective_columns(profile))
    active = db.scalar(
        select(func.count()).select_from(AnalysisRun)
        .where(AnalysisRun.owner_id == owner_id, AnalysisRun.status.in_(("queued", "running")))
    )
    if active >= MAX_ACTIVE_RUNS:
        raise AppError("too_many_active_runs", "Too many runs in progress; wait for one to finish.", 429)
    run = AnalysisRun(owner_id=owner_id, dataset_id=ds.id, features=selected, options=clean_options)
    db.add(run)
    db.commit()
    try:
        executor.submit_run(run.id)
    except Exception:
        run.status, run.error, run.finished_at = "failed", "The run could not be started.", utcnow()
        db.commit()
        raise AppError("run_submit_failed", "The run could not be started; please try again.", 503) from None
    return to_out(db, run, ds)


def get_owned_run(db: Session, owner_id: uuid.UUID, run_id: str) -> AnalysisRun:
    try:
        rid = uuid.UUID(run_id)
    except ValueError:
        raise _not_found() from None
    run = db.scalar(
        select(AnalysisRun)
        .where(AnalysisRun.id == rid, AnalysisRun.owner_id == owner_id)
        .execution_options(populate_existing=True)  # the worker updates rows from its own session
    )
    if run is None:
        raise _not_found()
    return run


def _summary_fields(run: AnalysisRun, ds: Dataset) -> dict:
    return dict(
        id=run.id, dataset_id=run.dataset_id, dataset_name=ds.original_name, niches=list(ds.niches),
        status=run.status, progress=run.progress, created_at=run.created_at, finished_at=run.finished_at,
    )


def to_out(db: Session, run: AnalysisRun, ds: Dataset) -> RunOut:
    done = set(db.scalars(select(RunResult.module).where(RunResult.run_id == run.id)))
    errors = run.stage_errors or {}
    stages = []
    for module, _fn, label, *_rest in pipeline_stages.selected_steps(list(run.features)):
        if module in errors:
            status = "failed"
        elif module in done:
            status = "done"
        elif run.status == "running" and run.current_stage == module:
            status = "running"
        else:
            status = "pending"
        stages.append(StageOut(module=module, label=label, status=status))
    return RunOut(
        **_summary_fields(run, ds), features=list(run.features), options=run.options or {}, current_stage=run.current_stage,
        stages=stages, error=run.error, stage_errors=errors,
    )


def get_run(db: Session, owner_id: uuid.UUID, run_id: str) -> RunOut:
    run = get_owned_run(db, owner_id, run_id)
    return to_out(db, run, db.get(Dataset, run.dataset_id))


def list_runs(db: Session, owner_id: uuid.UUID, limit: int) -> list[RunSummary]:
    rows = db.execute(
        select(AnalysisRun, Dataset)
        .join(Dataset, Dataset.id == AnalysisRun.dataset_id)
        .where(AnalysisRun.owner_id == owner_id)
        .order_by(AnalysisRun.created_at.desc())
        .limit(limit)
        .execution_options(populate_existing=True)
    ).all()
    return [RunSummary(**_summary_fields(run, ds)) for run, ds in rows]


def get_results(db: Session, owner_id: uuid.UUID, run_id: str) -> dict[str, dict]:
    run = get_owned_run(db, owner_id, run_id)
    if run.status in ("queued", "running"):
        raise AppError("run_not_finished", "The run has not finished yet.", 409)
    rows = db.scalars(select(RunResult).where(RunResult.run_id == run.id).order_by(RunResult.created_at))
    return {r.module: r.payload for r in rows}
