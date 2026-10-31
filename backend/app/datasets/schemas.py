import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ProfileOut(BaseModel):
    columns: dict[str, dict]
    capabilities: dict[str, bool]


class DatasetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    original_name: str
    niches: list[str]
    row_count: int
    col_count: int
    size_bytes: int
    created_at: datetime
    profile: ProfileOut | None = None


class PreviewOut(BaseModel):
    columns: list[str]
    rows: list[list[str | None]]


class RolesIn(BaseModel):
    overrides: dict[str, str | None]


class RoleSuggestionItem(BaseModel):
    column: str
    role: str
    reason: str


class RoleSuggestionOut(BaseModel):
    suggestions: list[RoleSuggestionItem]
    provider: str


class TargetOut(BaseModel):
    column: str
    task: str  # regression | classification
    role: str | None
    reason: str


class ForecastMetricOut(BaseModel):
    value: str
    label: str


class ForecastMetricsOut(BaseModel):
    metrics: list[ForecastMetricOut]
    granularity: str | None
