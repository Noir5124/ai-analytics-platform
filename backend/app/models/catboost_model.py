"""CatBoost candidate. Takes the raw input frame: numbers are median-filled, categories go in natively (no one-hot)."""
import numpy as np
import pandas as pd
from catboost import CatBoostClassifier, CatBoostRegressor
from sklearn.base import BaseEstimator, ClassifierMixin, RegressorMixin
from sklearn.model_selection import GroupShuffleSplit, train_test_split

SEED = 42
MISSING = "(missing)"
EVAL_SHARE = 0.1  # internal early-stopping split
ONE_HOT_MAX = 16


class _CatBoostBase(BaseEstimator):
    def __init__(self, iterations=500, learning_rate=0.05, depth=6, l2_leaf_reg=3.0, balanced=False, split="random",
                 groups=None):
        self.iterations = iterations
        self.learning_rate = learning_rate
        self.depth = depth
        self.l2_leaf_reg = l2_leaf_reg
        self.balanced = balanced
        self.split = split  # how the early-stopping part is cut: "random", "time" (latest rows) or "group"
        self.groups = groups  # group labels indexed by X's index labels (split == "group")

    def _prepare(self, X: pd.DataFrame) -> pd.DataFrame:
        out = X.copy()
        for c in self.numeric_:
            out[c] = pd.to_numeric(out[c], errors="coerce").astype(float).fillna(self.medians_[c])
        for c in self.categorical_:
            out[c] = out[c].astype(object).where(out[c].notna(), MISSING).astype(str)
        return out[self.columns_]

    def _fit_columns(self, X: pd.DataFrame) -> None:
        self.columns_ = list(X.columns)
        self.numeric_ = [c for c in X.columns if pd.api.types.is_numeric_dtype(X[c])]
        self.categorical_ = [c for c in X.columns if c not in self.numeric_]
        self.medians_ = {c: (float(X[c].median()) if X[c].notna().any() else 0.0) for c in self.numeric_}

    def _params(self) -> dict:
        return dict(iterations=self.iterations, learning_rate=self.learning_rate, depth=self.depth,
                    l2_leaf_reg=self.l2_leaf_reg, od_type="Iter", od_wait=50, thread_count=1, random_seed=SEED,
                    verbose=False, allow_writing_files=False,
                    one_hot_max_size=ONE_HOT_MAX)  # low-cardinality categories one-hot inside CatBoost: ~7x faster

    def _eval_split(self, frame: pd.DataFrame, stratify):
        """Positions of (fit part, early-stopping part): the evaluation part never precedes or shares groups with the fit part
        when the data is validated by time or group."""
        idx = np.arange(len(frame))
        if self.split == "time":  # rows arrive ordered by time
            cut = len(idx) - max(int(round(len(idx) * EVAL_SHARE)), 1)
            return idx[:cut], idx[cut:]
        if self.split == "group" and self.groups is not None:
            groups = np.asarray(self.groups)[frame.index.to_numpy()]
            return next(GroupShuffleSplit(1, test_size=EVAL_SHARE, random_state=SEED).split(idx, groups=groups))
        if stratify is not None and pd.Series(stratify).value_counts().min() < 2:
            stratify = None  # a class this rare cannot be split across both parts
        return train_test_split(idx, test_size=EVAL_SHARE, random_state=SEED, stratify=stratify)

    def _fit(self, model, X, y, stratify):
        self._fit_columns(X)
        frame = self._prepare(X)
        tr, ev = self._eval_split(frame, stratify)
        model.fit(frame.iloc[tr], np.asarray(y)[tr], cat_features=self.categorical_,
                  eval_set=(frame.iloc[ev], np.asarray(y)[ev]), use_best_model=True)
        self.model_ = model
        return self


class CatBoostReg(RegressorMixin, _CatBoostBase):
    def fit(self, X, y):
        return self._fit(CatBoostRegressor(**self._params()), X, y, None)

    def predict(self, X):
        return np.asarray(self.model_.predict(self._prepare(X)), dtype=float).ravel()


class CatBoostClf(ClassifierMixin, _CatBoostBase):
    def fit(self, X, y):
        params = self._params()
        if self.balanced:
            params["auto_class_weights"] = "Balanced"
        self.classes_ = np.array(sorted(pd.unique(np.asarray(y))))
        self._fit(CatBoostClassifier(**params), X, np.asarray(y), np.asarray(y))
        return self

    def predict_proba(self, X):
        return np.asarray(self.model_.predict_proba(self._prepare(X)))

    def predict(self, X):
        return self.classes_[self.predict_proba(X).argmax(axis=1)]
