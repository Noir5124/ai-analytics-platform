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
FORMULA_LIMIT = 0.98  # |Pearson r| between the target and a ratio / product of two inputs
FORMULA_GAIN = 0.02  # the combination must beat each input alone by this much, or the single-column check owns it
FORMULA_COLUMNS = 25  # only the inputs most correlated with the target are paired
FORMULA_ROWS = 20_000
FORMULA_MIN_ROWS = 30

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


def _pearson(u: np.ndarray, v: np.ndarray) -> float:
    du, dv = u - u.mean(), v - v.mean()
    denom = float(np.sqrt((du * du).sum() * (dv * dv).sum()))
    return float((du * dv).sum() / denom) if denom > 0 else 0.0


def formula_exclusions(X: pd.DataFrame, y: pd.Series, task: Task, target: str) -> list[dict]:
    """Inputs the target looks calculated from, as `{column, reason, score}` (regression only).

    Over pairs of numeric inputs (the 25 most correlated with the target, on at most 20k seeded rows) it checks whether
    the target is about a / b (b not zero) or a x b: |Pearson r| >= 0.98 on the rows where both are finite. A ratio
    drops its numerator (the denominator is a legitimate driver); a product drops both factors. A pair only counts when
    it beats each column alone by 0.02, so a column that already is the target is left to the plain correlation check."""
    if task != "regression" or len(X) < FORMULA_MIN_ROWS:
        return []
    if len(X) > FORMULA_ROWS:
        idx = X.sample(n=FORMULA_ROWS, random_state=SEED).index
        X, y = X.loc[idx], y.loc[idx]
    numeric = [c for c in X.columns if pd.api.types.is_numeric_dtype(X[c]) and not pd.api.types.is_bool_dtype(X[c])]
    target_values = y.to_numpy(dtype=float)
    columns = {c: X[c].to_numpy(dtype=float) for c in numeric}
    target_ok = np.isfinite(target_values)

    def alone(values: np.ndarray) -> float:
        ok = np.isfinite(values) & target_ok
        return abs(_pearson(values[ok], target_values[ok])) if ok.sum() >= FORMULA_MIN_ROWS else 0.0

    single = {c: alone(v) for c, v in columns.items()}
    chosen = sorted(numeric, key=lambda c: -single[c])[:FORMULA_COLUMNS]  # stable: ties keep column order
    hits: list[tuple[float, int, str, str, str]] = []
    for i, a in enumerate(chosen):
        for j, b in enumerate(chosen):
            if a == b:
                continue
            for kind in ("÷", "×"):
                if kind == "×" and j < i:
                    continue  # a x b equals b x a
                ok = np.isfinite(columns[a]) & np.isfinite(columns[b]) & target_ok
                if kind == "÷":
                    ok &= columns[b] != 0
                if ok.sum() < FORMULA_MIN_ROWS:
                    continue
                combined = columns[a][ok] / columns[b][ok] if kind == "÷" else columns[a][ok] * columns[b][ok]
                r = abs(_pearson(combined, target_values[ok]))
                if r >= FORMULA_LIMIT and r >= max(single[a], single[b]) + FORMULA_GAIN:
                    hits.append((r, len(hits), a, b, kind))
    found: dict[str, dict] = {}
    order = {c: n for n, c in enumerate(X.columns)}
    for r, _, a, b, kind in sorted(hits, key=lambda h: (-h[0], h[1])):
        if kind == "×" and order[b] < order[a]:
            a, b = b, a  # a product reads the same either way: name the factors in table order
        reason = f"{target} looks calculated as {a} {kind} {b}"
        for column in (a,) if kind == "÷" else (a, b):
            found.setdefault(column, {"column": column, "reason": reason, "score": round(r, 4)})
    return sorted(found.values(), key=lambda e: order[e["column"]])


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
