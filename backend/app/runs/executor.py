import json
import logging
import uuid
from concurrent.futures import ThreadPoolExecutor
from threading import Lock

import pandas as pd
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.core.errors import AppError
from app.datasets.models import Dataset, DatasetProfile, effective_columns
from app.datasets.reader import read_dataframe
from app.datasets.storage import delete_stored, load_decrypted, store_encrypted
from app.models.records import save_model
from app.pipeline import stages as pipeline_stages
from app.pipeline.clean import impute_counts
from app.runs.models import AnalysisRun, RunResult, utcnow

logger = logging.getLogger(__name__)

_pool: ThreadPoolExecutor | None = None
_pool_lock = Lock()


def _get_pool() -> ThreadPoolExecutor:
    global _pool
    with _pool_lock:
        if _pool is None:
            _pool = ThreadPoolExecutor(max_workers=get_settings().RUN_WORKERS, thread_name_prefix="run")
        return _pool


def submit_run(run_id: uuid.UUID) -> None:
    _get_pool().submit(_safe_execute, run_id)


def _safe_execute(run_id: uuid.UUID) -> None:
    try:
        execute_run(run_id)
    except Exception as exc:  # never log data; the type name is enough
        logger.error("Run %s crashed: %s", run_id, type(exc).__name__)


def shutdown() -> None:
    global _pool
    with _pool_lock:
        pool, _pool = _pool, None
    if pool is not None:
        pool.shutdown(wait=False, cancel_futures=True)


def _describe_error(exc: Exception) -> str:
    """Stage errors are shown to users and must never contain data values."""
    message = exc.message if isinstance(exc, AppError) else "Stage failed."
    return f"{type(exc).__name__}: {message}"


def _load_frame(ds: Dataset) -> pd.DataFrame:
    kind = ds.original_name.rsplit(".", 1)[-1].lower()
    return read_dataframe(load_decrypted(ds.stored_path), kind)


def _fail(db: Session, run: AnalysisRun, message: str) -> None:
    run.status = "failed"
    run.error = message
    run.current_stage = None
    run.finished_at = utcnow()
    db.commit()


def _handle_crash(db: Session, run_id: uuid.UUID, exc: Exception) -> None:
    """Roll back; if the run still exists mark it failed, else it was deleted mid-flight: stay quiet."""
    try:
        db.rollback()
        run = db.scalar(
            select(AnalysisRun).where(AnalysisRun.id == run_id).execution_options(populate_existing=True)
        )
        if run is None:
            return
        logger.error("Run %s failed: %s", run_id, type(exc).__name__)
        _fail(db, run, "The run failed unexpectedly.")
    except Exception as inner:
        db.rollback()
        logger.error("Run %s could not be marked failed: %s", run_id, type(inner).__name__)


def execute_run(run_id: uuid.UUID, session_factory=SessionLocal) -> None:
    db = session_factory()
    cleaned_path: str | None = None
    artifact_paths: list[str] = []  # stored but not yet committed with their row; removed if the commit fails
    try:
        run = db.get(AnalysisRun, run_id)
        ds = db.get(Dataset, run.dataset_id) if run else None
        profile = db.get(DatasetProfile, ds.id) if ds else None
        if run is None or ds is None or profile is None:
            return
        run.status = "running"
        run.started_at = utcnow()
        run.progress = 0
        db.commit()
        try:
            raw_df = _load_frame(ds)
        except Exception:
            _fail(db, run, "The dataset file could not be loaded.")
            return

        ctx = pipeline_stages.StageContext(
            columns=effective_columns(profile), niches=list(ds.niches), run_id=run.id, raw_df=raw_df,
            options=dict(run.options or {}),
        )
        steps = pipeline_stages.selected_steps(list(run.features))
        current_df, final_df = raw_df, None
        stage_errors: dict[str, str] = {}
        for i, (module, fn, *_rest) in enumerate(steps):
            run.current_stage = module
            db.commit()
            model_path: str | None = None
            try:
                result = fn(current_df.copy(), ctx)
                payload = dict(result.payload)
                record = payload.pop("model_record", None)  # persisted as a trained_models row, not as a result
                if result.warnings:
                    payload["warnings"] = list(result.warnings)
                json.dumps(payload, allow_nan=False)
                json.dumps(record, allow_nan=False)  # a non-serialisable payload is this stage's failure, not the run's
                if record is not None and "model" in result.artifacts:  # a storage failure fails this stage only
                    model_path = store_encrypted(run.owner_id, result.artifacts["model"])
                    artifact_paths.append(model_path)
                    save_model(db, run.id, model_path=model_path, **record)
            except Exception as exc:
                if model_path is not None:
                    db.rollback()  # drops a half-written trained_models row; earlier stages are already committed
                    delete_stored(model_path)
                    artifact_paths.remove(model_path)
                stage_errors[module] = _describe_error(exc)
                ctx.warnings_from[module] = stage_errors[module]
                current_df = final_df if final_df is not None else raw_df
            else:
                db.add(RunResult(run_id=run.id, module=module, payload=payload))
                ctx.results[module] = payload
                if module == "cleaning":
                    ctx.impute_counts = impute_counts(payload["actions"])
                if result.df is not None:
                    current_df = final_df = result.df
            run.stage_errors = dict(stage_errors)
            run.progress = int(100 * (i + 1) / len(steps))
            db.commit()
            artifact_paths.clear()  # committed: now owned by trained_models rows

        if final_df is not None:
            cleaned_path = store_encrypted(run.owner_id, final_df.to_csv(index=False).encode("utf-8"))
            run.cleaned_path = cleaned_path
        run.status = "partial" if stage_errors else "done"
        run.progress = 100
        run.current_stage = None
        run.finished_at = utcnow()
        db.commit()
        cleaned_path = None  # committed: now owned by the run row
    except Exception as exc:
        _handle_crash(db, run_id, exc)
    finally:
        if cleaned_path:
            delete_stored(cleaned_path)
        for path in artifact_paths:
            delete_stored(path)
        db.close()


def recover_interrupted_runs(session_factory=SessionLocal) -> int:
    with session_factory() as db:
        result = db.execute(
            update(AnalysisRun)
            .where(AnalysisRun.status.in_(("queued", "running")))
            .values(status="failed", error="interrupted by restart", current_stage=None, finished_at=utcnow())
        )
        db.commit()
        return result.rowcount
