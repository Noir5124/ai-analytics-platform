import uuid
from datetime import datetime

from pydantic import BaseModel


class FeatureOut(BaseModel):
    id: str
    label: str
    description: str
    group: str
    available: bool
    supported: bool
    reason: str | None


class RunIn(BaseModel):
    dataset_id: str
    features: list[str]
    options: dict = {}


class StageOut(BaseModel):
    module: str
    label: str
    status: str  # pending | running | done | failed


class RunSummary(BaseModel):
    id: uuid.UUID
    dataset_id: uuid.UUID
    dataset_name: str
    niches: list[str]
    status: str
    progress: int
    created_at: datetime
    finished_at: datetime | None


class RunOut(RunSummary):
    features: list[str]
    options: dict
    current_stage: str | None
    stages: list[StageOut]
    error: str | None
    stage_errors: dict[str, str]
