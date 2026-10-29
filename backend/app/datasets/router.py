from fastapi import APIRouter, Depends, File, Form, Request, Response, UploadFile
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.auth.deps import get_current_user
from app.auth.models import User
from app.chat.providers import get_provider
from app.chat.ratelimit import check_rate
from app.chat.role_suggest import suggest_roles
from app.core.config import get_settings
from app.core.db import get_db
from app.core.errors import AppError
from app.datasets import service
from app.datasets.schemas import DatasetOut, ForecastMetricsOut, PreviewOut, RolesIn, RoleSuggestionOut, TargetOut
from app.niches.registry import validate_niches

router = APIRouter(prefix="/api/datasets", tags=["datasets"])

CHUNK_SIZE = 1024 * 1024


def _ip(request: Request) -> str | None:
    return request.client.host if request.client else None


async def _read_limited(file: UploadFile) -> bytes:
    """Read in chunks; abort once over the limit (never holds more than limit + 1 chunk)."""
    settings = get_settings()
    limit = settings.MAX_UPLOAD_MB * 1024 * 1024
    parts: list[bytes] = []
    total = 0
    while chunk := await file.read(CHUNK_SIZE):
        total += len(chunk)
        if total > limit:
            raise AppError("file_too_large", f"File exceeds the {settings.MAX_UPLOAD_MB} MB limit.", 413)
        parts.append(chunk)
    return b"".join(parts)


@router.post("", response_model=DatasetOut, status_code=201)
async def upload(
    request: Request,
    file: UploadFile = File(...),
    niches: list[str] = Form(default=[]),
    niche: str | None = Form(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    selected = niches or ([niche] if niche else [])  # legacy clients send a single `niche`
    validate_niches(selected)
    raw = await _read_limited(file)
    return await run_in_threadpool(
        service.create_dataset, db, user.id, file.filename or "upload", raw, selected, _ip(request)
    )


@router.get("", response_model=list[DatasetOut])
def list_datasets(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return service.list_datasets(db, user.id)


@router.delete("", status_code=204)
def delete_all(request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    service.delete_all(db, user.id, _ip(request))
    return Response(status_code=204)


@router.get("/{dataset_id}", response_model=DatasetOut)
def get_dataset(dataset_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return service.get_dataset(db, user.id, service.parse_dataset_id(dataset_id))


@router.get("/{dataset_id}/preview", response_model=PreviewOut)
def preview(dataset_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return service.preview(db, user.id, service.parse_dataset_id(dataset_id))


@router.get("/{dataset_id}/targets", response_model=list[TargetOut])
def targets(dataset_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return service.targets(db, user.id, service.parse_dataset_id(dataset_id))


@router.get("/{dataset_id}/forecast-metrics", response_model=ForecastMetricsOut)
def forecast_metrics(dataset_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return service.forecast_metrics(db, user.id, service.parse_dataset_id(dataset_id))


@router.patch("/{dataset_id}/roles", response_model=DatasetOut)
def update_roles(
    dataset_id: str, body: RolesIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    return service.update_roles(db, user.id, service.parse_dataset_id(dataset_id), body.overrides)


def get_suggest_provider():
    """The configured LLM provider, or None. A dependency so tests can swap it."""
    return get_provider()


@router.post("/{dataset_id}/roles/suggest", response_model=RoleSuggestionOut)
def suggest_dataset_roles(
    dataset_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    provider=Depends(get_suggest_provider),
):
    ds_id = service.parse_dataset_id(dataset_id)
    service.get_owned(db, user.id, ds_id)  # 404 before anything else
    if provider is None:
        raise AppError("assistant_not_configured", "The AI assistant is not configured.", 503)
    check_rate(user.id)
    return suggest_roles(db, user.id, ds_id, provider)


@router.delete("/{dataset_id}", status_code=204)
def delete_dataset(
    dataset_id: str, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    service.delete_dataset(db, user.id, service.parse_dataset_id(dataset_id), _ip(request))
    return Response(status_code=204)
