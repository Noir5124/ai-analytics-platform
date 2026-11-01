"""Reference models on the same matrices the app's final model saw (after its leakage guard), scored on the outer
test rows. They show how far the app's fixed, explainable model set is from a tuned gradient-boosting model; they never
feed back into the app."""
import tempfile
import time

import numpy as np
import pandas as pd
from sklearn.compose import TransformedTargetRegressor
from sklearn.metrics import f1_score, mean_absolute_error, r2_score
from sklearn.model_selection import KFold, RandomizedSearchCV, StratifiedKFold

from evaluation.summary import gain

SEED = 42
SEARCH_CANDIDATES = 12
SEARCH_FOLDS = 3
SPACE = {
    "num_leaves": [8, 15, 31, 63], "learning_rate": [0.02, 0.05, 0.1], "min_child_samples": [10, 20, 40],
    "reg_lambda": [0.0, 1.0, 5.0, 20.0], "n_estimators": [150, 300, 600],
}


def _as_category(X_train: pd.DataFrame, X_test: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Text columns become pandas categories with the training levels (a level unseen in training becomes missing)."""
    train, test = X_train.copy(), X_test.copy()
    for name in train.columns:
        if not pd.api.types.is_numeric_dtype(train[name]):
            levels = pd.Index(sorted(train[name].dropna().astype(str).unique()))
            train[name] = pd.Categorical(train[name].astype(str).where(train[name].notna()), categories=levels)
            test[name] = pd.Categorical(test[name].astype(str).where(test[name].notna()), categories=levels)
    return train, test


def _baseline(task: str, y_train, y_test) -> dict:
    if task == "regression":
        guess = np.full(len(y_test), float(np.mean(y_train)))
        return {"score": r2_score(y_test, guess), "mae": mean_absolute_error(y_test, guess)}
    majority = pd.Series(y_train).value_counts().idxmax()
    labels = sorted(pd.Series(y_train).unique())
    return {"score": f1_score(y_test, np.full(len(y_test), majority), labels=labels, average="macro", zero_division=0),
            "mae": 0.0}


def _lightgbm(X_train, y_train, X_test, y_test, task: str, skewed: bool, imbalanced: bool) -> dict:
    import lightgbm as lgb

    X_train, X_test = _as_category(X_train, X_test)
    started = time.perf_counter()
    common = dict(verbose=-1, n_jobs=1, random_state=SEED)
    if task == "regression":
        base = lgb.LGBMRegressor(**common)
        log = skewed and bool((np.asarray(y_train) >= 0).all())
        estimator = (TransformedTargetRegressor(regressor=base, func=np.log1p, inverse_func=np.expm1) if log else base)
        prefix = "regressor__" if log else ""
        scoring = "neg_mean_absolute_error" if skewed else "r2"
        cv = KFold(SEARCH_FOLDS, shuffle=True, random_state=SEED)
    else:
        estimator = lgb.LGBMClassifier(class_weight="balanced" if imbalanced else None, **common)
        prefix, scoring = "", "f1_macro"
        cv = StratifiedKFold(SEARCH_FOLDS, shuffle=True, random_state=SEED)
    search = RandomizedSearchCV(estimator, {prefix + k: v for k, v in SPACE.items()}, n_iter=SEARCH_CANDIDATES, cv=cv,
                                scoring=scoring, n_jobs=1, random_state=SEED, error_score="raise")
    search.fit(X_train, y_train)
    pred = search.predict(X_test)
    seconds = time.perf_counter() - started
    base = _baseline(task, y_train, y_test)
    if task == "regression":
        score, mae = r2_score(y_test, pred), mean_absolute_error(y_test, pred)
    else:
        score, mae = f1_score(y_test, pred, labels=sorted(pd.Series(y_train).unique()), average="macro",
                              zero_division=0), 0.0
    return {"score": float(score), "gain": float(gain(task, skewed, score, base["score"], mae, base["mae"])),
            "seconds": round(seconds, 2)}


def _autogluon(X_train, y_train, X_test, y_test, task: str, skewed: bool, time_limit_s: int) -> dict:
    try:
        from autogluon.tabular import TabularPredictor
    except ImportError:
        return {"skipped": "autogluon not installed"}
    started = time.perf_counter()
    train = X_train.assign(__label__=np.asarray(y_train))
    with tempfile.TemporaryDirectory() as path:
        predictor = TabularPredictor(label="__label__", path=path, verbosity=0,
                                     problem_type="regression" if task == "regression" else None).fit(
            train, presets="medium_quality", time_limit=time_limit_s)
        pred = predictor.predict(X_test)
    base = _baseline(task, y_train, y_test)
    if task == "regression":
        score, mae = r2_score(y_test, pred), mean_absolute_error(y_test, pred)
    else:
        score, mae = f1_score(y_test, pred, labels=sorted(pd.Series(y_train).unique()), average="macro",
                              zero_division=0), 0.0
    return {"score": float(score), "gain": float(gain(task, skewed, score, base["score"], mae, base["mae"])),
            "seconds": round(time.perf_counter() - started, 2)}


def run_references(names: tuple[str, ...], X_train, y_train, X_test, y_test, task: str, skewed: bool,
                   time_limit_s: int = 90, imbalanced: bool = False) -> dict:
    """{name: {"score", "gain", "seconds"} | {"skipped": reason}}. Never raises: a failing reference is skipped with
    the exception type (no data values). `time_limit_s` bounds AutoGluon only; the LightGBM search is a fixed 12 x 3 fits."""
    out: dict = {}
    for name in names:
        try:
            if name == "lightgbm":
                out[name] = _lightgbm(X_train, y_train, X_test, y_test, task, skewed, imbalanced)
            elif name == "autogluon":
                out[name] = _autogluon(X_train, y_train, X_test, y_test, task, skewed, time_limit_s)
            else:
                out[name] = {"skipped": f"unknown reference {name}"}
        except ImportError:
            out[name] = {"skipped": f"{name} not installed"}
        except Exception as exc:  # noqa: BLE001
            out[name] = {"skipped": f"{type(exc).__name__}"}
    return out
