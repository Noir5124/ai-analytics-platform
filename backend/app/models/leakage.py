"""Leakage guard: inputs that (nearly) give the target away are removed before any model is trained."""
import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.model_selection import KFold, StratifiedKFold, cross_val_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder
from sklearn.tree import DecisionTreeClassifier, DecisionTreeRegressor

from app.models.targets import Task

CORRELATION_LIMIT = 0.98
SINGLE_FEATURE_LIMIT = 0.98
CLASS_MARGIN = 0.01  # accuracy must beat always guessing the commonest class by this much, or imbalance alone trips it
CHECK_ROWS = 10_000  # the single-feature check runs on a sample; it only needs to spot near-perfect predictors
SEED = 42
REASON = "possible leakage"


def _single_feature_score(x: pd.Series, y: pd.Series, task: Task) -> float:
    numeric = pd.api.types.is_numeric_dtype(x)
    X = x.to_frame()
    if task == "regression":
        tree, cv, scoring = DecisionTreeRegressor(max_depth=8, min_samples_leaf=5, random_state=SEED), \
            KFold(3, shuffle=True, random_state=SEED), "r2"
    else:
        tree, cv, scoring = DecisionTreeClassifier(max_depth=8, min_samples_leaf=5, random_state=SEED), \
            StratifiedKFold(3, shuffle=True, random_state=SEED), "accuracy"
    if numeric:
        model = make_pipeline(SimpleImputer(strategy="median"), tree)
    else:
        model = make_pipeline(SimpleImputer(strategy="most_frequent"),
                              OneHotEncoder(handle_unknown="ignore", max_categories=20), tree)
    return float(np.mean(cross_val_score(model, X, y, cv=cv, scoring=scoring)))


def leakage_exclusions(X: pd.DataFrame, y: pd.Series, task: Task) -> list[dict]:
    """Inputs to drop as `{column, reason: "possible leakage", score}`.

    A column is flagged when, for a numeric target, |Pearson r| >= 0.98 with it, or when a model using only that column
    scores >= 0.98 in 3-fold cross-validation (R2 for regression, accuracy for classification — and for classification
    also clearly above the majority-class rate, so a very imbalanced target alone does not flag everything)."""
    flagged: dict[str, float] = {}
    if task == "regression":
        for name in X.columns:
            if pd.api.types.is_numeric_dtype(X[name]):
                r = X[name].corr(y)
                if pd.notna(r) and abs(r) >= CORRELATION_LIMIT:
                    flagged[name] = float(abs(r))
    if len(X) > CHECK_ROWS:
        idx = X.sample(n=CHECK_ROWS, random_state=SEED).index
        Xs, ys = X.loc[idx], y.loc[idx]
    else:
        Xs, ys = X, y
    majority = float(ys.value_counts(normalize=True).iloc[0]) if task == "classification" else 0.0
    for name in X.columns:
        if name in flagged:
            continue
        score = _single_feature_score(Xs[name], ys, task)
        if score >= SINGLE_FEATURE_LIMIT and (task == "regression" or score - majority >= CLASS_MARGIN):
            flagged[name] = score
    return [{"column": name, "reason": REASON, "score": round(score, 4)} for name, score in flagged.items()]
