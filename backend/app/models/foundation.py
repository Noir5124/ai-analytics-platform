"""Optional TabICL candidate: a pretrained tabular foundation model that learns in context, run on the GPU.

Everything here works without torch or tabicl installed (the default CPU image has neither): `skip_reason` then says
why the model is not offered and nothing imports torch. The adapters expose the scikit-learn interface the leaderboard
uses (fit / predict / predict_proba / classes_) on the raw input frame and do their own preprocessing."""
import contextlib
import importlib.util
import logging

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, ClassifierMixin, RegressorMixin

logger = logging.getLogger(__name__)

MODEL = "tabicl"
MAX_ROWS = 20_000
MAX_FEATURES = 500
SEED = 42
MISSING = "(missing)"
N_ESTIMATORS = 8  # ensemble members (the library default)
BATCH_SIZE = 4  # ensemble members per forward pass: small enough for a 4 GB card

NO_GPU = "GPU not available"
TOO_LARGE = "Dataset too large for the GPU model"
OUT_OF_MEMORY = "GPU ran out of memory"
NO_REGRESSION = "Not available for number predictions"


class FoundationSkip(Exception):
    """The deep-learning model cannot run on this data or machine; `str(exc)` is the reason shown to the user."""


def _torch():
    """The torch module, or None when it is not installed (never raises)."""
    if importlib.util.find_spec("torch") is None:
        return None
    try:
        import torch
        return torch
    except Exception:  # a broken install must not break training
        return None


def _supports(task: str) -> bool:
    """Whether the installed tabicl has an estimator for the task."""
    if importlib.util.find_spec("tabicl") is None:
        return False
    import tabicl
    return hasattr(tabicl, "TabICLRegressor" if task == "regression" else "TabICLClassifier")


def engine_info() -> dict:
    """{gpu, device}: whether a CUDA GPU can run the deep-learning model, and its name."""
    torch = _torch()
    if torch is None or not torch.cuda.is_available() or importlib.util.find_spec("tabicl") is None:
        return {"gpu": False, "device": None}
    try:
        return {"gpu": True, "device": str(torch.cuda.get_device_name(0))}
    except Exception:
        return {"gpu": True, "device": "cuda"}


def skip_reason(task: str, n_rows: int, n_features: int) -> str | None:
    """Why TabICL is not a candidate for this problem, or None when it is."""
    if not engine_info()["gpu"]:
        return NO_GPU
    if not _supports(task):
        return NO_REGRESSION
    if n_rows > MAX_ROWS or n_features > MAX_FEATURES:
        return TOO_LARGE
    return None


def _is_oom(exc: BaseException) -> bool:
    torch = _torch()
    return bool((torch is not None and isinstance(exc, torch.cuda.OutOfMemoryError))
                or (isinstance(exc, RuntimeError) and "out of memory" in str(exc).lower()))


@contextlib.contextmanager
def _guard():
    """Turn a CUDA out-of-memory error into FoundationSkip (and free the memory it held)."""
    try:
        yield
    except Exception as exc:
        if not _is_oom(exc):
            raise
        torch = _torch()
        if torch is not None:
            torch.cuda.empty_cache()
        logger.warning("TabICL skipped: GPU ran out of memory")
        raise FoundationSkip(OUT_OF_MEMORY) from None


class _TabICLBase(BaseEstimator):
    """Turns the raw frame into the all-numeric float array TabICL expects: numbers are median-filled, categories
    (missing included) become integer codes, a category not seen in training becomes -1. `device=None` lets TabICL pick
    CUDA when present (training only offers the model when it is), so a stored model also loads on a machine without a
    GPU and just runs slower."""

    def __init__(self, n_estimators=N_ESTIMATORS, batch_size=BATCH_SIZE, device=None):
        self.n_estimators = n_estimators
        self.batch_size = batch_size
        self.device = device

    def _fit_columns(self, X: pd.DataFrame) -> None:
        self.columns_ = list(X.columns)
        self.numeric_ = [c for c in X.columns if pd.api.types.is_numeric_dtype(X[c])]
        self.categorical_ = [c for c in X.columns if c not in self.numeric_]
        self.medians_ = {c: (float(X[c].median()) if X[c].notna().any() else 0.0) for c in self.numeric_}
        self.categories_ = {c: sorted(set(self._text(X[c]))) for c in self.categorical_}

    @staticmethod
    def _text(s: pd.Series) -> pd.Series:
        return s.astype(object).where(s.notna(), MISSING).astype(str)

    def _prepare(self, X: pd.DataFrame) -> np.ndarray:
        cols = {}
        for c in self.numeric_:
            cols[c] = pd.to_numeric(X[c], errors="coerce").astype(float).fillna(self.medians_[c]).to_numpy()
        for c in self.categorical_:
            cols[c] = pd.Categorical(self._text(X[c]), categories=self.categories_[c]).codes.astype(float)
        return np.column_stack([cols[c] for c in self.columns_]).astype(np.float32)

    def _params(self) -> dict:
        return dict(n_estimators=self.n_estimators, batch_size=self.batch_size, device=self.device,
                    random_state=SEED, verbose=False)

    def _estimator(self):
        raise NotImplementedError

    def fit(self, X, y):
        self._fit_columns(X)
        model = self._estimator()
        with _guard():
            model.fit(self._prepare(X), np.asarray(y))
        self.model_ = model
        return self

    def _predict(self, name: str, X):
        with _guard():
            return getattr(self.model_, name)(self._prepare(X))


class TabICLClf(ClassifierMixin, _TabICLBase):
    def _estimator(self):
        from tabicl import TabICLClassifier
        return TabICLClassifier(**self._params())

    def fit(self, X, y):
        super().fit(X, y)
        self.classes_ = np.asarray(self.model_.classes_)
        return self

    def predict_proba(self, X):
        return np.asarray(self._predict("predict_proba", X), dtype=float)

    def predict(self, X):
        return self.classes_[self.predict_proba(X).argmax(axis=1)]


class TabICLReg(RegressorMixin, _TabICLBase):
    def _estimator(self):
        from tabicl import TabICLRegressor
        return TabICLRegressor(**self._params())

    def predict(self, X):
        return np.asarray(self._predict("predict", X), dtype=float).ravel()
