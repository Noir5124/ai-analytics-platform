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
    impute_counts: dict[str, int] = field(default_factory=dict)  # column -> cells cleaning filled in
    options: dict = field(default_factory=dict)  # per-feature run options, e.g. {"prediction": {"target": ...}}
    results: dict[str, dict] = field(default_factory=dict)  # payloads of stages that already succeeded, by module


@dataclass
class StageResult:
    payload: dict
    warnings: list[str] = field(default_factory=list)
    df: pd.DataFrame | None = None
    artifacts: dict[str, bytes] = field(default_factory=dict)  # files the executor stores encrypted (e.g. "model")


CLEANING_FAILED_RAW_WARNING = "cleaning failed — computed on raw data"


def cleaning_warnings(ctx: StageContext) -> list[str]:
    """Stage warning for stages that ran on the raw frame because cleaning failed."""
    return [CLEANING_FAILED_RAW_WARNING] if "cleaning" in ctx.warnings_from else []


Stage = Callable[[pd.DataFrame, StageContext], StageResult]

# (module_name, stage_fn, stage_label, feature). `feature` is the checklist feature id that selects the stage;
# None means the stage always runs (cleaning, quality). Registration order is execution order.
PIPELINE: list[tuple[str, Stage, str, str | None]] = []


def selected_steps(features: list[str]) -> list[tuple[str, Stage, str, str | None]]:
    """Stages a run executes: the always-on ones plus those whose feature was selected, in registration order.
    A 3-tuple entry (no feature) counts as always-on."""
    return [s for s in PIPELINE if (s[3] if len(s) > 3 else None) is None or s[3] in features]
