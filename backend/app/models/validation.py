"""Pick how models are tested, per dataset: later periods for dated data, unseen entities for repeated ids, else
shuffled folds. The same family is used for cross-validation, the holdout, the learning curve and tuning."""
from dataclasses import dataclass, replace

import numpy as np
import pandas as pd
from sklearn.model_selection import (
    GroupKFold, GroupShuffleSplit, KFold, StratifiedGroupKFold, StratifiedKFold, TimeSeriesSplit, train_test_split,
)

from app.kpis.timeaxis import parse_times, pick_time_column
from app.models.targets import Task

SEED = 42
FOLDS = 5
HOLDOUT = 0.2
GROUP_MAX_SHARE = 0.5  # distinct ids must be fewer than this share of the rows to count as "repeating"
MIN_TIME_SHARE = 0.5  # share of rows that must have a usable date for time validation
ENTITY_ROLES = ("customer_id", "employee_id", "patient_id", "product_id", "account_id", "driver_id", "vehicle_id",
                "doctor_id")

REASONS = {
    "time": "Rows are ordered by {column}, so models are tested on later periods than they learn from.",
    "group": "The same {column} appears in many rows, so models are tested on {column} values they have not seen.",
    "stratified": "Rows are shuffled and split into folds that keep the class mix.",
    "kfold": "Rows are shuffled and split into equal folds.",
}


def make_splitter(kind: str, task: Task, n_splits: int):
    """The sklearn splitter for a validation family. Group and time splitters need `values` at split time."""
    if kind == "time":
        return TimeSeriesSplit(n_splits=n_splits)
    if kind == "group":
        return (StratifiedGroupKFold(n_splits, shuffle=True, random_state=SEED) if task == "classification"
                else GroupKFold(n_splits))
    return (StratifiedKFold(n_splits, shuffle=True, random_state=SEED) if task == "classification"
            else KFold(n_splits, shuffle=True, random_state=SEED))


@dataclass(frozen=True)
class Validation:
    """How to split. `values` is aligned with the rows (time: sortable dates, group: ids) and None for the shuffled
    families. For kind "time" the rows must be ordered by `values` (see `arrange`) before any split is taken."""
    kind: str
    task: Task
    column: str | None
    reason: str
    values: np.ndarray | None = None

    @property
    def splitter(self):
        return make_splitter(self.kind, self.task, FOLDS)

    @property
    def groups(self) -> np.ndarray | None:
        return self.values if self.kind == "group" else None

    def splits(self, X, y, n_splits: int = FOLDS) -> list[tuple[np.ndarray, np.ndarray]]:
        return list(make_splitter(self.kind, self.task, n_splits).split(X, y, self.groups))

    def holdout_split(self, X, y) -> tuple[np.ndarray, np.ndarray]:
        n = len(y)
        if self.kind == "time":
            cut = n - int(round(n * HOLDOUT))
            return np.arange(cut), np.arange(cut, n)
        if self.kind == "group":
            return next(GroupShuffleSplit(n_splits=1, test_size=HOLDOUT, random_state=SEED).split(X, y, self.values))
        return train_test_split(np.arange(n), test_size=HOLDOUT, random_state=SEED,
                                stratify=y if self.task == "classification" else None)

    def take(self, positions: np.ndarray) -> "Validation":
        return replace(self, values=None if self.values is None else self.values[positions])

    def arrange(self, X: pd.DataFrame, y: pd.Series) -> tuple[pd.DataFrame, pd.Series, "Validation", int]:
        """(X, y, validation, rows_without_time). Time validation drops rows without a date and orders the rest by it
        (stable); the frames get a fresh 0..n-1 index. Other families return the inputs unchanged."""
        if self.kind != "time":
            return X, y, self, 0
        order = np.argsort(self.values, kind="stable")
        keep = order[~pd.isna(self.values[order])]
        dropped = int(len(order) - len(keep))
        return (X.iloc[keep].reset_index(drop=True), y.iloc[keep].reset_index(drop=True),
                replace(self, values=self.values[keep]), dropped)

    def payload(self, rows_without_time: int = 0) -> dict:
        out = {"kind": self.kind, "reason": self.reason}
        if self.column:
            out["column"] = self.column
        if self.kind == "time":
            out["rows_without_time"] = rows_without_time
        return out


def _time_values(df: pd.DataFrame, columns: dict) -> tuple[str, np.ndarray] | None:
    present = {n: c for n, c in columns.items() if n in df.columns}
    col = pick_time_column(present)
    if col is None:
        return None
    times = parse_times(df, col)
    if times.notna().mean() < MIN_TIME_SHARE or times.nunique() < FOLDS + 1:
        return None
    return col, times.to_numpy()


def _group_values(df: pd.DataFrame, columns: dict) -> tuple[str, np.ndarray] | None:
    for name, info in columns.items():
        if name not in df.columns or info.get("type") != "id" or info.get("role") not in ENTITY_ROLES:
            continue
        s = df[name]
        if s.notna().all() and s.nunique() < GROUP_MAX_SHARE * len(s) and s.nunique() >= FOLDS:
            return name, pd.factorize(s)[0]
    return None


def _time_usable(values: np.ndarray, task: Task, y: pd.Series) -> bool:
    """Every expanding-window training part must contain every class, or a classifier cannot be fitted."""
    keep = ~pd.isna(values)
    order = np.argsort(values[keep], kind="stable")
    ys = y.to_numpy()[keep][order]
    if len(ys) < 2 * FOLDS:
        return False
    if task != "classification":
        return True
    classes = set(np.unique(ys))
    return all(set(np.unique(ys[tr])) == classes for tr, _ in TimeSeriesSplit(FOLDS).split(ys))


def shuffled_validation(task: Task) -> Validation:
    kind = "stratified" if task == "classification" else "kfold"
    return Validation(kind, task, None, REASONS[kind])


def choose_validation(df: pd.DataFrame, columns: dict, task: Task, y: pd.Series) -> Validation:
    """Deterministic choice for the rows of `df`, which must be aligned with `y` (same length and order)."""
    time = _time_values(df, columns)
    if time and _time_usable(time[1], task, y):
        return Validation("time", task, time[0], REASONS["time"].format(column=time[0]), time[1])
    group = _group_values(df, columns)
    if group:
        return Validation("group", task, group[0], REASONS["group"].format(column=group[0]), group[1])
    return shuffled_validation(task)
