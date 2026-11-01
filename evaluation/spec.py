"""Contracts shared by the evaluation harness. Never imported by backend/app."""
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Literal, TypedDict

import pandas as pd


@dataclass(frozen=True)
class DatasetSpec:
    key: str                              # snake_case id used everywhere, e.g. "bank_marketing"
    title: str
    source: Literal["openml", "uci", "sklearn", "repo"]
    source_id: str                        # OpenML data id, UCI id, sklearn loader name, or repo-relative path
    licence: str                          # as stated by the publisher, e.g. "CC BY 4.0"
    niches: list[str]                     # app niche ids, first = primary, e.g. ["marketing"]
    target: str
    task: Literal["regression", "classification"]
    loader: Callable[[Path], pd.DataFrame]   # cache dir -> RAW frame (no cleaning), target column present
    time_column: str | None = None        # date column, used for the harness's outer split (time) when set
    group_column: str | None = None       # repeated entity column, used for the outer split (entity) when set
    max_rows: int = 12_500   # total rows; 80% (10,000) go to the app, 20% to the outer test
    traits: tuple[str, ...] = ()          # subset of: numeric, categorical_heavy, date, entities, leak_trap, messy, imbalanced, skewed, small
    why: str = ""                         # one sentence for docs/evaluation/datasets.md
    expect: dict = field(default_factory=dict)   # e.g. {"leak_trap": "total_amount", "kind": "detectable"}
    references: tuple[str, ...] = ("lightgbm",)  # add "autogluon" for at most 4 datasets


class RunRecord(TypedDict, total=False):
    key: str
    status: Literal["ok", "skipped", "error", "timeout"]
    reason: str | None
    rows_loaded: int
    rows_used: int
    n_inputs: int
    sampled: bool
    task: str
    primary_metric: str
    skewed_target: bool
    imbalanced: bool
    validation_kind: str
    # app, 5-fold CV
    score_mean: float
    score_std: float
    baseline_mean: float
    gain: float
    mae_gain: float | None
    models: dict            # {model: {"mean": float, "std": float, "tied": bool}}
    best_model: str
    best_scoring_model: str
    tied_with: list[str]
    weak_model: bool
    suspiciously_good: bool
    interval: dict | None   # {"holdout_coverage", "avg_width" | "avg_set_size"} from the app's own holdout
    excluded_features: list[dict]   # [{"column", "reason"}]
    importance: list[dict]          # [{"feature", "share"}] as shown to the user
    seconds: float
    # harness-only, independent 20% split
    outer: dict             # {"n_test", "score", "baseline_score", "gain", "mae", "baseline_mae", "auc"|None, "coverage": float|None}
    references: dict        # {"lightgbm": {"score", "gain", "seconds"}, ...}
