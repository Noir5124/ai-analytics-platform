"""Train the fixed candidate models with cross-validation, pick the best, and explain it. All metrics are held-out."""
import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier, DummyRegressor
from sklearn.ensemble import (
    HistGradientBoostingClassifier, HistGradientBoostingRegressor, RandomForestClassifier, RandomForestRegressor,
)
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import confusion_matrix
from sklearn.model_selection import KFold, StratifiedKFold, cross_validate, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from app.charts.spec import clean
from app.models.targets import Task

SEED = 42
FOLDS = 5
MAX_TRAIN_ROWS = 50_000
MAX_POINTS = 500
IMPORTANCE_ROWS = 2_000  # permutation importance scores a sample of the holdout; it is the slowest step
TOP_FEATURES = 10
WEAK_MARGIN = 0.05
SUSPICIOUS_SCORE = 0.95  # a best score this high usually means a leak the single-column checks could not see
SUSPICIOUS_SCORE_CONCENTRATED = 0.85  # ... or this high with two inputs holding nearly all the importance
CONCENTRATION = 0.90
# Forest bounds so a 50k-row run stays inside its time budget: each tree sees at most ~RF_TREE_ROWS rows, leaves hold
# at least 5, and regression splits consider a third of the columns (classification uses the sqrt default).
RF_TREE_ROWS = 3_000
RF_MIN_LEAF = 5
PRIMARY = {"regression": "r2", "classification": "f1_macro"}
BASELINE = "baseline"


def _preprocessor(X: pd.DataFrame, scale: bool, dense: bool) -> ColumnTransformer:
    numeric = [c for c in X.columns if pd.api.types.is_numeric_dtype(X[c])]
    categorical = [c for c in X.columns if c not in numeric]
    num_steps = [("impute", SimpleImputer(strategy="median"))] + ([("scale", StandardScaler())] if scale else [])
    parts = []
    if numeric:
        parts.append(("num", Pipeline(num_steps), numeric))
    if categorical:
        onehot = OneHotEncoder(handle_unknown="ignore", max_categories=20, sparse_output=not dense, dtype=np.float32)
        parts.append(("cat", Pipeline([("impute", SimpleImputer(strategy="most_frequent")), ("onehot", onehot)]),
                      categorical))
    return ColumnTransformer(parts, sparse_threshold=0.0 if dense else 0.3)


def _candidates(task: Task, X: pd.DataFrame) -> dict[str, Pipeline]:
    reg = task == "regression"
    fold_rows = 0.8 * len(X)  # a CV training fold
    rf = dict(n_estimators=200, random_state=SEED, n_jobs=1, min_samples_leaf=RF_MIN_LEAF,
              max_samples=None if fold_rows <= RF_TREE_ROWS else RF_TREE_ROWS / fold_rows)
    models = {
        BASELINE: (DummyRegressor(strategy="mean") if reg else DummyClassifier(strategy="most_frequent"), False, False),
        "linear": (Ridge(alpha=1.0) if reg else LogisticRegression(max_iter=1000), True, False),
        "random_forest": (RandomForestRegressor(max_features=0.33, **rf) if reg else
                          RandomForestClassifier(**rf), False, True),
        "gradient_boosting": (HistGradientBoostingRegressor(random_state=SEED) if reg else
                              HistGradientBoostingClassifier(random_state=SEED), False, True),
    }
    return {name: Pipeline([("prep", _preprocessor(X, scale, dense)), ("model", est)])
            for name, (est, scale, dense) in models.items()}


def _scoring(task: Task, y: pd.Series) -> dict[str, str]:
    if task == "regression":
        return {"r2": "r2", "mae": "neg_mean_absolute_error", "rmse": "neg_root_mean_squared_error"}
    scoring = {"accuracy": "accuracy", "f1_macro": "f1_macro"}
    if y.nunique() == 2:
        scoring["roc_auc"] = "roc_auc"  # multiclass AUC is left out
    return scoring


def _fold_stats(scores: dict, scoring: dict[str, str]) -> dict:
    out = {}
    for name in scoring:
        values = np.asarray(scores[f"test_{name}"], dtype=float)
        if name in ("mae", "rmse"):
            values = -values  # sklearn reports errors negated
        if not np.isfinite(values).all():
            raise ValueError(f"metric {name} was not finite")
        out[name] = {"mean": float(values.mean()), "std": float(values.std())}
    return out


def _holdout_points(actual: np.ndarray, predicted: np.ndarray) -> list[dict]:
    idx = np.arange(len(actual))
    if len(idx) > MAX_POINTS:
        idx = np.sort(np.random.default_rng(SEED).choice(idx, size=MAX_POINTS, replace=False))
    return [{"actual": float(actual[i]), "predicted": float(predicted[i])} for i in idx]


def _importance(model: Pipeline, X_hold: pd.DataFrame, y_hold: pd.Series, task: Task) -> list[dict]:
    if len(X_hold) > IMPORTANCE_ROWS:
        idx = X_hold.sample(n=IMPORTANCE_ROWS, random_state=SEED).index
        X_hold, y_hold = X_hold.loc[idx], y_hold.loc[idx]
    result = permutation_importance(model, X_hold, y_hold, scoring=PRIMARY[task], n_repeats=5, random_state=SEED,
                                    n_jobs=1)
    means = np.clip(result.importances_mean, 0, None)  # a column that does not help is zero, not negative
    total = float(means.sum())
    if total <= 0:
        return []
    order = np.argsort(-means, kind="stable")[:TOP_FEATURES]
    return [{"feature": str(X_hold.columns[i]), "share": float(means[i] / total)} for i in order if means[i] > 0]


def train_and_select(X: pd.DataFrame, y: pd.Series, task: Task) -> tuple[dict, Pipeline]:
    """Cross-validate the four candidates, pick the best non-baseline model by mean primary metric, explain it.

    Returns (result, pipeline). `result` is JSON-safe and holds aggregates only (the holdout points are the one
    row-level piece, capped at 500 and flagged by the caller). `pipeline` is the best model refit on all training rows.
    The baseline is never "best", so the explained and deployed model is always a real one; `weak_model` says when
    it does not clearly beat the baseline."""
    sample_capped = len(X) > MAX_TRAIN_ROWS
    if sample_capped:
        if task == "classification":  # stratified, so rarer classes keep their share
            X, _, y, _ = train_test_split(X, y, train_size=MAX_TRAIN_ROWS, random_state=SEED, stratify=y)
        else:
            idx = X.sample(n=MAX_TRAIN_ROWS, random_state=SEED).index
            X, y = X.loc[idx], y.loc[idx]
        X, y = X.reset_index(drop=True), y.reset_index(drop=True)
    scoring = _scoring(task, y)
    cv = (KFold(FOLDS, shuffle=True, random_state=SEED) if task == "regression"
          else StratifiedKFold(FOLDS, shuffle=True, random_state=SEED))
    primary = PRIMARY[task]
    candidates = _candidates(task, X)
    leaderboard = []
    for name, pipe in candidates.items():
        scores = cross_validate(pipe, X, y, cv=cv, scoring=scoring, n_jobs=1, error_score="raise")
        leaderboard.append({"model": name, "metrics": _fold_stats(scores, scoring)})
    leaderboard.sort(key=lambda row: -row["metrics"][primary]["mean"])
    real = [row for row in leaderboard if row["model"] != BASELINE]
    best_row = real[0]
    best_name = best_row["model"]
    baseline_row = next(row for row in leaderboard if row["model"] == BASELINE)
    best_score = best_row["metrics"][primary]["mean"]
    weak = best_score - baseline_row["metrics"][primary]["mean"] < WEAK_MARGIN

    X_tr, X_ho, y_tr, y_ho = train_test_split(
        X, y, test_size=0.2, random_state=SEED, stratify=y if task == "classification" else None)
    held = clone(candidates[best_name]).fit(X_tr, y_tr)
    predicted = held.predict(X_ho)

    result: dict = {
        "task": task, "primary_metric": primary, "leaderboard": leaderboard, "best_model": best_name,
        "baseline_model": BASELINE, "weak_model": bool(weak), "importance": _importance(held, X_ho, y_ho, task), "sample_capped": sample_capped, "rows_used": int(len(X)),
    }
    top2 = sum(i["share"] for i in result["importance"][:2])
    result["suspiciously_good"] = bool(
        best_score >= SUSPICIOUS_SCORE or (best_score >= SUSPICIOUS_SCORE_CONCENTRATED and top2 >= CONCENTRATION))
    if task == "regression":
        result["holdout_points"] = _holdout_points(y_ho.to_numpy(dtype=float), np.asarray(predicted, dtype=float))
    else:
        labels = sorted(y.unique().tolist())
        result["classes"] = labels
        result["confusion_matrix"] = {
            "labels": labels, "counts": confusion_matrix(y_ho, predicted, labels=labels).astype(int).tolist(),
        }
    final = clone(candidates[best_name]).fit(X, y)
    return clean(result), final
