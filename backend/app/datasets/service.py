import hashlib
import uuid

import pandas as pd
from cryptography.fernet import InvalidToken
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.audit import actions
from app.audit.service import record_audit
from app.core.errors import AppError
from app.datasets.forecast_metrics import forecast_metrics as forecast_metrics_for
from app.datasets.models import Dataset, DatasetProfile, effective_columns
from app.datasets.reader import read_dataframe
from app.datasets.schemas import DatasetOut, PreviewOut, ProfileOut
from app.datasets.storage import delete_stored, load_decrypted, store_encrypted
from app.datasets.validation import sanitize_filename, validate_upload
from app.models.records import TrainedModel
from app.models.targets import suggest_targets
from app.niches.registry import validate_niches
from app.niches.roles import ROLES
from app.pipeline.capabilities import compute_capabilities
from app.pipeline.profile import profile_dataframe
from app.runs.models import AnalysisRun

PREVIEW_ROWS = 20


def _not_found() -> AppError:
    return AppError("not_found", "Dataset not found.", 404)


def parse_dataset_id(value: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except ValueError:
        raise _not_found() from None


def get_owned(db: Session, owner_id: uuid.UUID, dataset_id: uuid.UUID) -> Dataset:
    ds = db.scalar(select(Dataset).where(Dataset.id == dataset_id, Dataset.owner_id == owner_id))
    if ds is None:
        raise _not_found()
    return ds


def to_out(ds: Dataset, profile: DatasetProfile | None = None) -> DatasetOut:
    out = DatasetOut.model_validate(ds)
    if profile is not None:
        out.profile = ProfileOut(columns=effective_columns(profile), capabilities=profile.capabilities)
    return out


def _load_raw(ds: Dataset) -> bytes:
    try:
        return load_decrypted(ds.stored_path)
    except (InvalidToken, OSError, ValueError):
        raise AppError("file_unavailable", "The stored file could not be read.", 500) from None


def create_dataset(
    db: Session, owner_id: uuid.UUID, filename: str, raw: bytes, niches: list[str], ip: str | None
) -> DatasetOut:
    validate_niches(niches)
    name = sanitize_filename(filename)
    kind = validate_upload(name, raw[:8192], len(raw))
    df = read_dataframe(raw, kind)
    profile_data = profile_dataframe(df, niches)

    stored_path = store_encrypted(owner_id, raw)
    try:
        ds = Dataset(
            owner_id=owner_id,
            original_name=name,
            stored_path=stored_path,
            niches=list(niches),
            row_count=profile_data["row_count"],
            col_count=profile_data["col_count"],
            size_bytes=len(raw),
            file_hash=hashlib.sha256(raw).hexdigest(),
        )
        db.add(ds)
        db.flush()
        profile = DatasetProfile(
            dataset_id=ds.id,
            columns=profile_data["columns"],
            role_overrides={},
            capabilities=profile_data["capabilities"],
        )
        db.add(profile)
        record_audit(db, actions.UPLOAD, owner_id, ip, {"dataset_id": str(ds.id), "size_bytes": len(raw)})
        db.commit()
    except Exception:
        db.rollback()
        delete_stored(stored_path)
        raise
    return to_out(ds, profile)


def list_datasets(db: Session, owner_id: uuid.UUID) -> list[DatasetOut]:
    rows = db.scalars(
        select(Dataset).where(Dataset.owner_id == owner_id).order_by(Dataset.created_at.desc())
    ).all()
    return [to_out(ds) for ds in rows]


def get_dataset(db: Session, owner_id: uuid.UUID, dataset_id: uuid.UUID) -> DatasetOut:
    ds = get_owned(db, owner_id, dataset_id)
    return to_out(ds, db.get(DatasetProfile, ds.id))


def preview(db: Session, owner_id: uuid.UUID, dataset_id: uuid.UUID) -> PreviewOut:
    ds = get_owned(db, owner_id, dataset_id)
    kind = ds.original_name.rsplit(".", 1)[-1].lower()
    head = read_dataframe(_load_raw(ds), kind).head(PREVIEW_ROWS)
    rows = [[None if pd.isna(v) else str(v) for v in row] for row in head.itertuples(index=False, name=None)]
    return PreviewOut(columns=[str(c) for c in head.columns], rows=rows)


def targets(db: Session, owner_id: uuid.UUID, dataset_id: uuid.UUID) -> list[dict]:
    ds = get_owned(db, owner_id, dataset_id)
    return suggest_targets(effective_columns(db.get(DatasetProfile, ds.id)))


def forecast_metrics(db: Session, owner_id: uuid.UUID, dataset_id: uuid.UUID) -> dict:
    ds = get_owned(db, owner_id, dataset_id)
    columns = effective_columns(db.get(DatasetProfile, ds.id))
    try:
        df = read_dataframe(load_decrypted(ds.stored_path), ds.original_name.rsplit(".", 1)[-1].lower())
    except Exception:  # the period length is a nicety; the metric list does not need the file
        df = None
    return forecast_metrics_for(columns, list(ds.niches), df)


def update_roles(
    db: Session, owner_id: uuid.UUID, dataset_id: uuid.UUID, overrides: dict[str, str | None]
) -> DatasetOut:
    """Merge role overrides; a null value explicitly unmaps the column (no role)."""
    ds = get_owned(db, owner_id, dataset_id)
    profile = db.get(DatasetProfile, ds.id)
    for column, role in overrides.items():
        if column not in profile.columns:
            raise AppError("unknown_column", f"Unknown column: {column}", 400)
        if role is not None and role not in ROLES:
            raise AppError("unknown_role", f"Unknown role: {role}", 400)
        actual = profile.columns[column]["type"]
        if role is not None and ROLES[role].expected_type != actual:
            expected = ROLES[role].expected_type
            raise AppError(
                "role_type_mismatch",
                f"{column} is {actual}; {role} needs a {expected} column.",
                400,
                {"column": column, "role": role, "expected_type": expected, "actual_type": actual},
            )
    merged = dict(profile.role_overrides or {})
    for column, role in overrides.items():
        merged[column] = role
        if role is None:
            continue
        if ROLES[role].multi:
            continue
        # A single-column role maps to one column: whichever other column holds it now is explicitly unmapped.
        for other, info in profile.columns.items():
            if other != column and merged.get(other, info["role"]) == role:
                merged[other] = None
    profile.role_overrides = merged
    profile.capabilities = compute_capabilities(effective_columns(profile), ds.row_count)
    db.commit()
    return to_out(ds, profile)


def _stored_paths(ds: Dataset) -> list[str]:
    return [p for p in (ds.stored_path, ds.cleaned_path) if p]


def _delete_runs(db: Session, *where) -> list[str]:
    """Delete run rows first, in the caller's transaction, and return their cleaned and trained-model files. Deleting before the
    dataset means a run finishing concurrently either committed its path (returned here) or fails to update
    its vanished row and cleans up its own file."""
    run_ids = select(AnalysisRun.id).where(*where)
    model_paths = db.scalars(delete(TrainedModel).where(TrainedModel.run_id.in_(run_ids)).returning(TrainedModel.model_path))
    paths = [p for p in model_paths if p]
    cleaned = db.scalars(delete(AnalysisRun).where(*where).returning(AnalysisRun.cleaned_path))
    return paths + [p for p in cleaned if p]


def delete_dataset(db: Session, owner_id: uuid.UUID, dataset_id: uuid.UUID, ip: str | None) -> None:
    ds = get_owned(db, owner_id, dataset_id)
    paths = _stored_paths(ds) + _delete_runs(db, AnalysisRun.dataset_id == ds.id)
    db.delete(ds)  # profile goes via ON DELETE CASCADE
    record_audit(db, actions.DELETE, owner_id, ip, {"dataset_id": str(dataset_id)})
    db.commit()
    for p in paths:
        delete_stored(p)


def delete_all(db: Session, owner_id: uuid.UUID, ip: str | None) -> None:
    datasets = db.scalars(select(Dataset).where(Dataset.owner_id == owner_id)).all()
    paths = [p for ds in datasets for p in _stored_paths(ds)] + _delete_runs(db, AnalysisRun.owner_id == owner_id)
    db.execute(delete(Dataset).where(Dataset.owner_id == owner_id))
    record_audit(db, actions.DELETE_ALL, owner_id, ip, {"count": len(datasets)})
    db.commit()
    for p in paths:
        delete_stored(p)
