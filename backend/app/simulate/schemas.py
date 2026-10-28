import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class SimulateIn(BaseModel):
    inputs: dict[str, Any] = Field(default_factory=dict)


class SimulateOut(BaseModel):
    output: dict
    baseline_output: dict
    delta: Any  # regression: number; classification: {class: probability change}; formula: {kpi id: change}
    warnings: list[dict]


class ScenarioIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    inputs: dict[str, Any] = Field(default_factory=dict)


class ScenarioOut(BaseModel):
    id: uuid.UUID
    name: str
    inputs: dict
    outputs: dict  # {"output", "baseline_output", "delta"} as computed by the server when the scenario was saved
    created_at: datetime


class CounterfactualIn(BaseModel):
    inputs: dict[str, Any] = Field(default_factory=dict)  # the current driver values (others at baseline)
    goal: dict[str, Any]  # classification: {target_class}; regression: {change_pct}


class CounterfactualOut(BaseModel):
    goal: dict
    current: dict
    found: bool
    already_achieved: bool = False
    suggestions: list[dict]
    evaluations: int
    note: str
    model_note: str | None = None
