from collections.abc import Callable
from dataclasses import dataclass, field
from uuid import UUID

import pandas as pd


@dataclass
class StageContext:
    columns: dict
    niches: list[str]
    run_id: UUID
    raw_df: pd.DataFrame | None = None
    warnings_from: dict[str, str] = field(default_factory=dict)


@dataclass
class StageResult:
    payload: dict
    warnings: list[str] = field(default_factory=list)
    df: pd.DataFrame | None = None


Stage = Callable[[pd.DataFrame, StageContext], StageResult]

# (module_name, stage_fn, stage_label); later tasks append ("cleaning", ...), ("quality", ...).
PIPELINE: list[tuple[str, Stage, str]] = []
