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

# (module_name, stage_fn, stage_label, feature). `feature` is the checklist feature id that selects the stage;
# None means the stage always runs (cleaning, quality). Registration order is execution order.
PIPELINE: list[tuple[str, Stage, str, str | None]] = []


def selected_steps(features: list[str]) -> list[tuple[str, Stage, str, str | None]]:
    """Stages a run executes: the always-on ones plus those whose feature was selected, in registration order.
    A 3-tuple entry (no feature) counts as always-on."""
    return [s for s in PIPELINE if (s[3] if len(s) > 3 else None) is None or s[3] in features]
