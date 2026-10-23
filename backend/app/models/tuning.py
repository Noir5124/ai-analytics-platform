"""Light per-dataset tuning for the boosting models. The search runs inside `fit`, so wrapped in cross-validation it only
ever sees a fold's training rows: the evaluation fold is never used to choose settings."""
import logging
import time

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, ClassifierMixin, RegressorMixin, clone
from sklearn.experimental import enable_halving_search_cv  # noqa: F401  (registers HalvingRandomSearchCV)
from sklearn.model_selection import HalvingRandomSearchCV, train_test_split

from app.models.targets import Task
from app.models.validation import SEED, make_splitter

logger = logging.getLogger(__name__)

TUNE_ROWS = 5_000  # the search learns from at most this many rows of the training fold
TUNE_MAX_ROWS = 20_000  # above this many rows tuning is skipped
TUNE_BUDGET_SECONDS = 60.0  # ... and once the stage has run this long
CANDIDATES = 8
FACTOR = 3
INNER_FOLDS = 3
# A search costs about SEARCH_FITS fits at its full sample size. One probe fit on PROBE_ROWS rows gives the per-row
# cost; the sample shrinks until the search should take at most SEARCH_SECONDS, and below MIN_TUNE_ROWS it is skipped.
SEARCH_SECONDS = 8.0
SEARCH_FITS = 40
PROBE_ROWS = 1_000
MIN_TUNE_ROWS = 500

# Small fixed spaces, keyed by the estimator's own parameter names.
HGB_SPACE = {"learning_rate": [0.03, 0.06, 0.1], "max_leaf_nodes": [7, 15, 31], "min_samples_leaf": [10, 20, 40],
             "l2_regularization": [0.0, 1.0, 5.0]}
CATBOOST_SPACE = {"depth": [4, 6, 8], "learning_rate": [0.03, 0.05, 0.1], "l2_leaf_reg": [1, 3, 10]}

SKIPPED_ROWS = f"Skipped above {TUNE_MAX_ROWS:,} rows to keep the run fast"
SKIPPED_TIME = "Skipped because the run was already taking long"
SKIPPED_SLOW = "Skipped because the settings search would be slow on this data"
SEARCH_FAILED = "The settings search could not run on this data"


def skip_reason(n_rows: int, started: float) -> str | None:
    """Why tuning is not attempted for a run of `n_rows` rows that started at time.monotonic() == `started`."""
    if n_rows > TUNE_MAX_ROWS:
        return SKIPPED_ROWS
    if time.monotonic() - started > TUNE_BUDGET_SECONDS:
        return SKIPPED_TIME
    return None


def _sample(X: pd.DataFrame, y: pd.Series, rows: int, task: Task, kind: str) -> tuple[pd.DataFrame, pd.Series]:
    """At most `rows` rows of the training fold: the latest ones for time data, else a seeded random sample."""
    if len(X) <= rows:
        return X, y
    if kind == "time":
        return X.iloc[-rows:], y.iloc[-rows:]
    keep, _ = train_test_split(np.arange(len(X)), train_size=rows, random_state=SEED,
                               stratify=y if task == "classification" else None)
    keep.sort()
    return X.iloc[keep], y.iloc[keep]


def plan_rows(estimator, X: pd.DataFrame, y: pd.Series, task: Task, kind: str) -> int:
    """Rows each search may use (at most TUNE_ROWS), judged once per model from one fit on a small probe sample so every
    fold searches alike. 0 means the search would be too slow here and tuning should be skipped."""
    rows = min(len(X), TUNE_ROWS)
    try:
        probe_X, probe_y = _sample(X, y, PROBE_ROWS, task, kind)
        started = time.perf_counter()
        clone(estimator).fit(probe_X, probe_y)
        per_row = (time.perf_counter() - started) / len(probe_X)
        rows = min(rows, int(SEARCH_SECONDS / max(per_row * SEARCH_FITS, 1e-9)))
    except Exception as exc:  # the searches will hit the same problem and fall back to defaults
        logger.warning("tuning probe failed: %s", type(exc).__name__)
    return rows if rows >= min(len(X), MIN_TUNE_ROWS) else 0


def tune(estimator, X: pd.DataFrame, y: pd.Series, task: Task, splitter_kind: str, space: dict, scoring: str,
         groups: np.ndarray | None = None, rows: int = TUNE_ROWS) -> tuple[dict | None, dict]:
    """Halving random search over `space` (keys are `estimator` parameter paths) on a sample of at most `rows` rows.
    Returns (best_params, info). best_params is None when the search could not run; the caller then keeps the
    defaults and `info["reason"]` says why. `groups`, for group validation, is indexed by X's index labels."""
    Xs, ys = _sample(X, y, rows, task, splitter_kind)
    try:
        kwargs, resources = {}, {"min_resources": "exhaust"}  # the default "smallest" starts at a handful of rows
        if splitter_kind == "time":  # an expanding window's smallest training part bounds the rows a candidate gets
            resources["max_resources"] = max(len(Xs) // (INNER_FOLDS + 1), 1)
        if splitter_kind == "group":
            kwargs["groups"] = np.asarray(groups)[Xs.index.to_numpy()]
        search = HalvingRandomSearchCV(
            estimator, space, n_candidates=CANDIDATES, factor=FACTOR,
            cv=make_splitter(splitter_kind, task, INNER_FOLDS), scoring=scoring, random_state=SEED, refit=False,
            n_jobs=1, error_score="raise", **resources)
        search.fit(Xs, ys, **kwargs)
    except Exception as exc:  # tuning is an extra; a failed search must never fail the run
        logger.warning("tuning failed: %s", type(exc).__name__)
        return None, {"tuned": False, "reason": SEARCH_FAILED}
    return dict(search.best_params_), {"tuned": True, "reason": None, "rows": int(len(Xs))}


class _Tuned(BaseEstimator):
    """Wraps a pipeline: `fit` tunes it on the rows it is given (a CV training fold) and then fits it on all of them.
    With `fixed` set no search runs and those settings are used (the final refit reuses the holdout fit's choice)."""

    def __init__(self, estimator, space, task, kind, scoring, groups=None, fixed=None, search_rows=TUNE_ROWS):
        self.estimator = estimator
        self.space = space
        self.task = task
        self.kind = kind
        self.scoring = scoring
        self.groups = groups
        self.fixed = fixed
        self.search_rows = search_rows

    def fit(self, X, y):
        if self.fixed is not None:
            params, info = self.fixed, {"tuned": True, "reason": None}
        else:
            params, info = tune(self.estimator, X, y, self.task, self.kind, self.space, self.scoring, self.groups,
                              self.search_rows)
        model = clone(self.estimator)
        if params:
            model.set_params(**params)
        self.estimator_ = model.fit(X, y)
        self.best_params_, self.tune_info_ = params, info
        return self

    def predict(self, X):
        return self.estimator_.predict(X)


class TunedRegressor(RegressorMixin, _Tuned):
    pass


class TunedClassifier(ClassifierMixin, _Tuned):
    @property
    def classes_(self):
        return self.estimator_.classes_

    def predict_proba(self, X):
        return self.estimator_.predict_proba(X)


def tuned(estimator, space, task: Task, kind: str, scoring: str, groups=None):
    cls = TunedRegressor if task == "regression" else TunedClassifier
    return cls(estimator, space, task, kind, scoring, groups)
