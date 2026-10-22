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
CHECK_ROWS = 10_000  # the single-feature check runs on a sample; it only needs to spot near-perfect predictors
SEED = 42
REASON = "possible leakage"
DERIVED_REASON = "derived from the target"

# Target role -> input roles that are the target's own ingredients (or restatements), so a model using them only
# re-learns the formula. Applied to input columns by their effective role.
DERIVATION_RULES: dict[str, frozenset[str]] = {
    "late_flag": frozenset({"delivery_time", "promised_time", "delay", "status"}),
    "status": frozenset({"late_flag", "delivery_time", "promised_time", "delay"}),
    "revenue": frozenset({"price", "quantity", "discount"}),
    "profit": frozenset({"revenue", "cost", "margin"}),
    "margin": frozenset({"profit", "revenue", "cost"}),
    "stockout_flag": frozenset({"inventory_level", "safety_stock", "reorder_point"}),
}


def derived_exclusions(columns: dict, target: str, inputs: list[str]) -> list[dict]:
    """Input columns whose role is one of the target role's ingredients, as `{column, reason}`."""
    ingredients = DERIVATION_RULES.get(columns.get(target, {}).get("role") or "", frozenset())
    return [{"column": name, "reason": DERIVED_REASON} for name in inputs
            if (columns.get(name) or {}).get("role") in ingredients]


def _single_feature_score(x: pd.Series, y: pd.Series, task: Task) -> float:
    numeric = pd.api.types.is_numeric_dtype(x)
    X = x.to_frame()
    if task == "regression":
        tree, cv, scoring = DecisionTreeRegressor(max_depth=8, min_samples_leaf=5, random_state=SEED), \
            KFold(3, shuffle=True, random_state=SEED), "r2"
    else:
        tree, cv, scoring = DecisionTreeClassifier(max_depth=8, min_samples_leaf=5, random_state=SEED), \
            StratifiedKFold(3, shuffle=True, random_state=SEED), "balanced_accuracy"
    if numeric:
        model = make_pipeline(SimpleImputer(strategy="median"), tree)
    else:
        model = make_pipeline(SimpleImputer(strategy="most_frequent"),
                              OneHotEncoder(handle_unknown="ignore", max_categories=20), tree)
    return float(np.mean(cross_val_score(model, X, y, cv=cv, scoring=scoring)))


def leakage_exclusions(X: pd.DataFrame, y: pd.Series, task: Task) -> list[dict]:
    """Inputs to drop as `{column, reason: "possible leakage", score}`.

    A column is flagged when, for a numeric target, |Pearson r| >= 0.98 with it, or when a model using only that column
    scores >= 0.98 in 3-fold cross-validation (R2 for regression, balanced accuracy for classification, which sits at
    chance for a column that does not help, so a very imbalanced target alone does not flag everything)."""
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
    for name in X.columns:
        if name in flagged:
            continue
        score = _single_feature_score(Xs[name], ys, task)
        if score >= SINGLE_FEATURE_LIMIT:
            flagged[name] = score
    return [{"column": name, "reason": REASON, "score": round(score, 4)} for name, score in flagged.items()]
