from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user
from app.auth.models import User
from app.core.db import get_db
from app.datasets.service import parse_dataset_id
from app.runs import service
from app.runs.schemas import FeatureOut, RunIn, RunOut, RunSummary

router = APIRouter(prefix="/api", tags=["runs"])


@router.get("/datasets/{dataset_id}/features", response_model=list[FeatureOut])
def dataset_features(dataset_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return service.dataset_features(db, user.id, parse_dataset_id(dataset_id))


@router.post("/runs", response_model=RunOut, status_code=201)
def create_run(body: RunIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return service.create_run(db, user.id, body.dataset_id, body.features, body.options)


@router.get("/runs", response_model=list[RunSummary])
def list_runs(
    limit: int = Query(default=20, ge=1, le=service.MAX_LIST),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return service.list_runs(db, user.id, limit)


@router.get("/runs/{run_id}", response_model=RunOut)
def get_run(run_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return service.get_run(db, user.id, run_id)


@router.get("/runs/{run_id}/results")
def get_results(run_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return service.get_results(db, user.id, run_id)
