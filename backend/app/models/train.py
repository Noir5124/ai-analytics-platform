"""Train the fixed candidate models with cross-validation, pick the best, and explain it. All metrics are held-out."""
import logging
import time

import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits
from sklearn.base import BaseEstimator, ClassifierMixin, clone
from sklearn.compose import ColumnTransformer, TransformedTargetRegressor
from sklearn.dummy import DummyClassifier, DummyRegressor
from sklearn.ensemble import (
    HistGradientBoostingClassifier, HistGradientBoostingRegressor, RandomForestClassifier, RandomForestRegressor,
)
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import confusion_matrix
from sklearn.model_selection import cross_validate, learning_curve, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from app.charts.spec import clean
from app.models import conformal, foundation
from app.models.catboost_model import CatBoostClf, CatBoostReg
from app.models.targets import Task
from app.models.ties import apply_tie_rule
from app.models.tuning import CATBOOST_SPACE, HGB_SPACE, TUNE_ROWS, _Tuned, search_rows, skip_reason, tuned
from app.models.validation import Validation, make_splitter, shuffled_validation

logger = logging.getLogger(__name__)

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
# Class-weighted boosting is several times slower per fit in scikit-learn (and badly so with many OpenMP threads), so
# it runs on one thread and, on big training sets, learns from a stratified sample of this many rows (the forests are
# capped in the same spirit by RF_TREE_ROWS).
WEIGHTED_HGB_ROWS = 10_000
PRIMARY = {"regression": "r2", "classification": "f1_macro"}
BASELINE = "baseline"
IMBALANCE_SHARE = 0.30  # a class rarer than this makes the classifiers weight classes
SKEW_LIMIT = 1.0  # sample skewness above this (target >= 0 everywhere) -> fit on log1p(target)
GAP_OVERFIT = 0.10  # train score minus held-out score
GAP_SEVERE = 0.25
UNSTABLE_STD = 0.15  # spread of the primary score across CV folds
LC_MAX_ROWS = 20_000
LC_SIZES = [0.1, 0.3, 0.6, 1.0]
LC_FOLDS = 3
LC_GAIN = 0.01  # held-out gain over the last step that still counts as "more data helps"
LC_GAP = 0.05
# Skewed regression targets are diagnosed on typical error (MAE): R2 is dominated by a few extreme rows there.
MAE_GAP_OVERFIT = 0.30  # relative: (held-out MAE - training MAE) / held-out MAE
MAE_GAP_SEVERE = 0.50
MAE_GAP_MIN_VS_BASELINE = 0.05  # the gap must also be this share of the simple guess's error: (held-out - training MAE) / baseline MAE
MAE_NO_SIGNAL = 0.10  # MAE improvement over the simple guess below this = no signal
LC_MAE_GAIN = 0.03  # last step lowers held-out MAE by more than this share ...
LC_FAILED = "Learning curve could not be computed"
LC_BUDGET_SECONDS = 75.0  # skipped when the run has already taken this long
LC_SLOW = "Skipped because the run was already taking long."
LC_MAE_RATIO = 1.3  # ... and held-out MAE is still above training MAE x this
MAE_UNSTABLE_CV = 0.30  # skewed targets: spread of the held-out MAE across folds, relative to its mean


class _RowCapped(ClassifierMixin, BaseEstimator):
    """Fits the wrapped classifier on one thread, on a seeded, class-stratified sample of at most `max_rows` rows."""

    def __init__(self, estimator, max_rows):
        self.estimator = estimator
        self.max_rows = max_rows

    def fit(self, X, y):
        keep = np.arange(len(y))
        if len(keep) > self.max_rows:
            keep, _ = train_test_split(keep, train_size=self.max_rows, random_state=SEED, stratify=y)
        with threadpool_limits(limits=1, user_api="openmp"):
            self.estimator_ = clone(self.estimator).fit(X[keep], np.asarray(y)[keep])
        self.classes_ = self.estimator_.classes_
        return self

    def predict(self, X):
        return self.estimator_.predict(X)

    def predict_proba(self, X):
        return self.estimator_.predict_proba(X)


MODEL_LABELS = {"linear": "the linear model", "random_forest": "the random forest", "gradient_boosting": "gradient boosting",
                "catboost": "CatBoost"}


def _deploy_row(leaderboard: list[dict], best_name: str) -> dict:
    """The model the what-if simulator and counterfactuals use: the recommended one, unless that is the GPU-only
    foundation model, in which case the best (leaderboard is sorted best first) model that loads without torch."""
    if best_name != foundation.MODEL:
        return next(row for row in leaderboard if row["model"] == best_name)
    return next(row for row in leaderboard if row["model"] not in (BASELINE, foundation.MODEL))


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


def _candidates(task: Task, X: pd.DataFrame, imbalanced: bool = False, log_target: bool = False) -> dict[str, Pipeline]:
    reg = task == "regression"
    fold_rows = 0.8 * len(X)  # a CV training fold
    rf = dict(n_estimators=200, random_state=SEED, n_jobs=1, min_samples_leaf=RF_MIN_LEAF,
              max_samples=None if fold_rows <= RF_TREE_ROWS else RF_TREE_ROWS / fold_rows)
    weight = (lambda mode: {"class_weight": mode}) if imbalanced else (lambda mode: {})
    # Regularised boosting: shallow trees, early stopping and L2 keep it from memorising small datasets.
    hgb = dict(early_stopping=True, max_leaf_nodes=15, min_samples_leaf=20, l2_regularization=1.0,
               learning_rate=0.06, max_iter=300, random_state=SEED)
    models = {
        BASELINE: (DummyRegressor(strategy="mean") if reg else DummyClassifier(strategy="most_frequent"), False, False),
        "linear": (Ridge(alpha=1.0) if reg else LogisticRegression(max_iter=1000, **weight("balanced")), True, False),
        "random_forest": (RandomForestRegressor(max_features=0.33, **rf) if reg else
                          RandomForestClassifier(**rf, **weight("balanced_subsample")), False, True),
        "gradient_boosting": (HistGradientBoostingRegressor(**hgb) if reg else
                              HistGradientBoostingClassifier(**hgb, **weight("balanced")), False, True),
    }
    if imbalanced:
        est, scale, dense = models["gradient_boosting"]
        models["gradient_boosting"] = (_RowCapped(est, WEIGHTED_HGB_ROWS), scale, dense)
    if reg and log_target:
        # log1p is not applied to the linear model: exp() of a linear extrapolation blows up on unseen rows
        models = {name: (est if name in (BASELINE, "linear") else
                         TransformedTargetRegressor(regressor=est, func=np.log1p, inverse_func=np.expm1),
                         scale, dense)
                  for name, (est, scale, dense) in models.items()}
    pipes = {name: Pipeline([("prep", _preprocessor(X, scale, dense)), ("model", est)])
             for name, (est, scale, dense) in models.items()}
    # CatBoost reads categories natively, so it takes the raw frame (it fills and encodes inside).
    cat = CatBoostReg() if reg else CatBoostClf(balanced=imbalanced)
    if reg and log_target:
        cat = TransformedTargetRegressor(regressor=cat, func=np.log1p, inverse_func=np.expm1)
    pipes["catboost"] = Pipeline([("model", cat)])
    return pipes


def _foundation_candidate(task: Task, X: pd.DataFrame, log_target: bool):
    """(pipeline, None) for the optional GPU model, or (None, reason it is not offered). Takes the raw frame."""
    reason = foundation.skip_reason(task, len(X), X.shape[1])
    if reason:
        return None, reason
    reg = task == "regression"
    est = foundation.TabICLReg() if reg else foundation.TabICLClf()
    if reg and log_target:
        est = TransformedTargetRegressor(regressor=est, func=np.log1p, inverse_func=np.expm1)
    return Pipeline([("model", est)]), None


def _param_prefix(pipe: Pipeline) -> str:
    """Parameter path from the pipeline to the boosting estimator (through the log1p and row-cap wrappers)."""
    est, path = pipe.named_steps["model"], "model__"
    if isinstance(est, TransformedTargetRegressor):
        est, path = est.regressor, path + "regressor__"
    return path + "estimator__" if isinstance(est, _RowCapped) else path


def _with_tuning(candidates: dict[str, Pipeline], task: Task, validation: Validation, scoring: str,
                 n_features: int | None = None) -> dict:
    """Wrap the two boosting candidates so each fit tunes itself on the rows it is given. CatBoost's internal early-stopping
    split follows the validation family too."""
    spaces = {"gradient_boosting": HGB_SPACE, "catboost": CATBOOST_SPACE}
    out = dict(candidates)
    for name, space in spaces.items():
        pipe = candidates[name]
        prefix = _param_prefix(pipe)
        groups = validation.values if validation.kind == "group" else None
        if name == "catboost":
            pipe.set_params(**{prefix + "split": validation.kind, prefix + "groups": groups})
        family = "gradient_boosting_weighted" if isinstance(pipe.named_steps["model"], _RowCapped) else name
        rows = search_rows(family, n_features) if n_features else TUNE_ROWS
        out[name] = tuned(pipe, {prefix + k: v for k, v in space.items()}, task, validation.kind, scoring, groups, rows)
    return out


def _scoring(task: Task, y: pd.Series) -> dict[str, str]:
    if task == "regression":
        return {"r2": "r2", "mae": "neg_mean_absolute_error", "rmse": "neg_root_mean_squared_error"}
    scoring = {"accuracy": "accuracy", "f1_macro": "f1_macro", "balanced_accuracy": "balanced_accuracy"}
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


def fit_label(cv_score: float, baseline_score: float, gap: float) -> str:
    """Fit label from scores: "no_signal" beats the gap labels."""
    if cv_score - baseline_score < WEAK_MARGIN:
        return "no_signal"
    if gap > GAP_SEVERE:
        return "overfitting_severe"
    if gap > GAP_OVERFIT:
        return "overfitting"
    return "good"


def fit_label_mae(improvement: float, rel_gap: float, gap_vs_baseline: float) -> str:
    """Fit label from typical error: improvement over the simple guess and the relative train/held-out gap. A relative
    gap only counts as overfitting when it is also meaningful next to the simple guess's error: a near-perfect model
    (held-out 0.08 vs training 0.05 against a guess of 2.19) has a large relative gap but nothing worth warning about."""
    if improvement < MAE_NO_SIGNAL:
        return "no_signal"
    if gap_vs_baseline < MAE_GAP_MIN_VS_BASELINE:
        return "good"
    if rel_gap > MAE_GAP_SEVERE:
        return "overfitting_severe"
    if rel_gap > MAE_GAP_OVERFIT:
        return "overfitting"
    return "good"


def _diagnose(leaderboard: list[dict], primary: str, skewed: bool) -> None:
    """Add train score, gap, fit label and instability to every row, in place. On a skewed regression target the
    train/held-out comparison uses MAE (relative gap) instead of R2."""
    base_row = next(r for r in leaderboard if r["model"] == BASELINE)
    base = base_row["metrics"][primary]["mean"]
    base_mae = base_row["metrics"]["mae"]["mean"] if skewed else None
    for row in leaderboard:
        stat = row["metrics"][primary]
        row["train"] = row.pop("train_score")
        if skewed:
            cv_mae = row["metrics"]["mae"]["mean"]
            row["cv_mae"] = cv_mae
            row["gap"] = (cv_mae - row["train_mae"]) / cv_mae if cv_mae > 0 else 0.0
        else:
            row.pop("train_mae", None)
            row["gap"] = row["train"] - stat["mean"]
        row["gap_reliable"] = True
        if row["model"] == BASELINE:
            row["fit"], row["unstable"] = None, False
            continue
        if skewed:
            improvement = 1 - row["cv_mae"] / base_mae if base_mae > 0 else 0.0
            vs_guess = (row["cv_mae"] - row["train_mae"]) / base_mae if base_mae > 0 else 0.0
            row["fit"] = fit_label_mae(improvement, row["gap"], vs_guess)
            mae_stat = row["metrics"]["mae"]
            row["unstable"] = bool(mae_stat["mean"] > 0 and mae_stat["std"] / mae_stat["mean"] > MAE_UNSTABLE_CV)
        else:
            row["fit"] = fit_label(stat["mean"], base, row["gap"])
            row["unstable"] = bool(stat["std"] > UNSTABLE_STD)


def _learning_curve(pipe: Pipeline, X: pd.DataFrame, y: pd.Series, task: Task, validation: Validation,
                    mae: bool = False) -> tuple[dict | None, str | None]:
    """Train vs held-out primary score at growing training sizes, for the chosen model only."""
    if len(X) > LC_MAX_ROWS:
        return None, f"Skipped for datasets above {LC_MAX_ROWS:,} rows to keep the run fast."
    try:
        sizes, train, test = learning_curve(
            clone(pipe), X, y, train_sizes=LC_SIZES, cv=make_splitter(validation.kind, task, LC_FOLDS),
            groups=validation.groups, shuffle=validation.kind != "time",  # time keeps its order; sorted uploads
            random_state=SEED, scoring="neg_mean_absolute_error" if mae else PRIMARY[task], n_jobs=1, error_score="raise")
    except Exception as exc:  # a missing curve must never fail the run
        logger.warning("learning curve failed: %s", type(exc).__name__)
        return None, LC_FAILED
    train_m, cv_m = train.mean(axis=1), test.mean(axis=1)
    if mae:  # sklearn reports errors negated
        train_m, cv_m = -train_m, -cv_m
    if not (np.isfinite(train_m).all() and np.isfinite(cv_m).all()):
        return None, LC_FAILED
    if mae:
        helps = bool(cv_m[-2] > 0 and (cv_m[-2] - cv_m[-1]) / cv_m[-2] > LC_MAE_GAIN and cv_m[-1] > train_m[-1] * LC_MAE_RATIO)
    else:
        helps = bool((cv_m[-1] - cv_m[-2]) > LC_GAIN and (train_m[-1] - cv_m[-1]) > LC_GAP)
    return {"sizes": [int(n) for n in sizes], "train": train_m.tolist(), "cv": cv_m.tolist(), "more_data_helps": helps,
            "metric": "mae" if mae else "score"}, None


def _cap_rows(X: pd.DataFrame, y: pd.Series, validation: Validation, task: Task):
    """(X, y, validation, capped): a seeded sample of MAX_TRAIN_ROWS rows (stratified for classes) when larger."""
    if len(X) <= MAX_TRAIN_ROWS:
        return X, y, validation, False
    keep, _ = train_test_split(np.arange(len(X)), train_size=MAX_TRAIN_ROWS, random_state=SEED,
                               stratify=y if task == "classification" else None)
    keep.sort()
    return X.iloc[keep].reset_index(drop=True), y.iloc[keep].reset_index(drop=True), validation.take(keep), True


def _evaluate(candidates: dict, X, y, splits, scoring: dict, primary: str, task: Task,
              started: float, keep: dict | None = None, dropped: list | None = None) -> list[dict]:
    """Cross-validate every candidate on `splits`; a row per model with held-out metrics, training score, tuned flag.
    A tunable model that must skip tuning (too many rows, run already slow) is swapped, in `candidates`, for its plain
    pipeline before any fold, so all its folds, the holdout fit and the final fit treat it alike. When `keep` is given
    it receives each model's per-fold fitted estimators (conformal calibration reuses them: no extra fits). A candidate
    that raises FoundationSkip (the GPU model ran out of memory) is dropped and listed in `dropped`, never fails the run."""
    leaderboard = []
    for name, pipe in list(candidates.items()):
        skipped = skip_reason(len(X), started) if isinstance(pipe, _Tuned) else None
        if skipped:
            candidates[name] = pipe = pipe.estimator
        is_tuned = isinstance(pipe, _Tuned)
        try:
            scores = cross_validate(pipe, X, y, cv=splits, scoring=scoring, n_jobs=1, error_score="raise",
                                    return_train_score=True, return_estimator=True)
        except foundation.FoundationSkip as exc:
            del candidates[name]
            (dropped if dropped is not None else []).append({"model": name, "reason": str(exc)})
            continue
        if keep is not None:
            keep[name] = scores["estimator"]
        row = {"model": name, "metrics": _fold_stats(scores, scoring)}
        train_score = float(np.mean(scores[f"train_{primary}"]))
        if not np.isfinite(train_score):
            raise ValueError("training score was not finite")
        row["train_score"] = train_score
        if task == "regression":
            row["train_mae"] = float(-np.mean(scores["train_mae"]))
        infos = [e.tune_info_ for e in scores["estimator"]] if is_tuned else []
        row["tuned"] = bool(infos) and all(i["tuned"] for i in infos)
        row["tuning_note"] = skipped or next((i["reason"] for i in infos if i["reason"]), None)
        row["tuning_rows"] = max((i.get("rows", 0) for i in infos), default=0) or None if row["tuned"] else None
        leaderboard.append(row)
    return leaderboard


def _add_conformal(result: dict, task: Task, folds: list, splits: list, X, y, held, X_ho, y_ho,
                   log_target: bool, hold_idx=None) -> None:
    """Set `interval` (regression) or `prediction_set` (classification): a 90% range calibrated on out-of-fold
    predictions of the recommended model, with its coverage on the holdout. Never fails the run."""
    key = "interval" if task == "regression" else "prediction_set"
    result[key], result["range_unavailable_reason"] = None, conformal.UNAVAILABLE
    try:
        oof = conformal.oof_predictions(folds, splits, X, y, task, exclude=hold_idx)
        if oof is None:
            return
        truth, pred = oof
        if task == "regression":
            params = conformal.calibrate_regression(truth, pred, log_target)
            if params:
                result[key] = conformal.holdout_regression(params, y_ho, held.predict(X_ho))
        else:
            classes = sorted(y.unique().tolist())
            params = conformal.calibrate_classification(truth, pred, classes)
            if params:
                result[key] = conformal.holdout_classification(params, y_ho, held.predict_proba(X_ho), classes)
    except Exception as exc:  # a missing range must never fail the run
        logger.warning("conformal calibration failed: %s", type(exc).__name__)
        return
    if result[key]:
        result["range_unavailable_reason"] = None


def train_and_select(X: pd.DataFrame, y: pd.Series, task: Task,
                     validation: Validation | None = None) -> tuple[dict, Pipeline]:
    """Cross-validate the candidates, pick the recommended non-baseline model, explain it. Models are ranked by mean
    primary metric (lowest held-out MAE for a skewed number target); models tied with the best are listed and the
    simplest of them is recommended.

    `validation` (from `choose_validation`, aligned with X/y) sets how folds, the holdout and the learning curve are
    split; without it rows are shuffled. Returns (result, pipeline). `result` is JSON-safe and holds aggregates only (the
    holdout points are the one row-level piece, capped at 500 and flagged by the caller). `pipeline` is the recommended
    model refit on all training rows. The baseline is never recommended, so the explained and deployed model is always
    a real one; `weak_model` says when it does not clearly beat the baseline."""
    started = time.monotonic()
    X, y, validation, sample_capped = _cap_rows(X, y, validation or shuffled_validation(task), task)
    X, y, validation, rows_without_time = validation.arrange(X, y)
    scoring = _scoring(task, y)
    primary = PRIMARY[task]
    imbalanced, minority_share, skewed, log_target = False, None, False, False
    if task == "classification":
        shares = y.value_counts(normalize=True)
        minority_share = float(shares.min())
        # Rarer than 30% and rarer than an even split would give, so many-class targets are not all "rare".
        imbalanced = bool(minority_share < min(IMBALANCE_SHARE, 0.75 / len(shares)))
    else:
        skewed = bool(y.skew() > SKEW_LIMIT)
        log_target = skewed and bool((y >= 0).all())
    plain = _candidates(task, X, imbalanced, log_target)
    candidates = _with_tuning(plain, task, validation, "neg_mean_absolute_error" if skewed else primary, X.shape[1])
    skipped: list[dict] = []
    gpu_model, gpu_reason = _foundation_candidate(task, X, log_target)
    if gpu_model is not None:
        candidates[foundation.MODEL] = gpu_model
    else:
        skipped.append({"model": foundation.MODEL, "reason": gpu_reason})
    splits = validation.splits(X, y)
    fold_models: dict = {}
    leaderboard = _evaluate(candidates, X, y, splits, scoring, primary, task, started, keep=fold_models, dropped=skipped)
    _diagnose(leaderboard, primary, skewed)
    train_idx, hold_idx = validation.holdout_split(X, y)
    X_tr, X_ho, y_tr, y_ho = X.iloc[train_idx], X.iloc[hold_idx], y.iloc[train_idx], y.iloc[hold_idx]
    while True:
        # Skewed number targets rank by typical error (lowest MAE first): R2 is dominated by a few extreme rows there.
        leaderboard.sort(key=(lambda row: row["metrics"]["mae"]["mean"]) if skewed
                         else (lambda row: -row["metrics"][primary]["mean"]))
        best_row, tied_with = apply_tie_rule(leaderboard, primary, skewed, BASELINE)
        best_name = best_row["model"]
        try:
            held = clone(candidates[best_name]).fit(X_tr, y_tr)
            predicted = held.predict(X_ho)
            break
        except foundation.FoundationSkip as exc:  # the GPU model fits in CV but not at full size: rank without it
            skipped.append({"model": best_name, "reason": str(exc)})
            leaderboard = [row for row in leaderboard if row["model"] != best_name]
            del candidates[best_name], fold_models[best_name]
    # Everything below explains the model this computer can run (`model_in_use`): the leaderboard winner, unless that is
    # the GPU-only foundation model, then the best model that loads without torch.
    best_scoring = best_name
    best_row = _deploy_row(leaderboard, best_name)
    if best_row["model"] != best_name:
        best_name = best_row["model"]
        held = clone(candidates[best_name]).fit(X_tr, y_tr)
        predicted = held.predict(X_ho)
    baseline_row = next(row for row in leaderboard if row["model"] == BASELINE)
    best_score = best_row["metrics"][primary]["mean"]
    if skewed:
        base_mae = baseline_row["metrics"]["mae"]["mean"]
        weak = not (base_mae > 0 and 1 - best_row["metrics"]["mae"]["mean"] / base_mae >= MAE_NO_SIGNAL)
    else:
        weak = best_score - baseline_row["metrics"][primary]["mean"] < WEAK_MARGIN

    best_folds = fold_models[best_name]
    del fold_models
    final = clone(candidates[best_name])
    if isinstance(final, _Tuned):  # no second search: the final model reuses what the holdout fit chose
        final.set_params(fixed=held.best_params_ or {})
    final.fit(X, y)
    # a tuned model is stored as the plain pipeline it chose; the learning curve reuses the settings it found
    final_pipe = final.estimator_ if isinstance(final, _Tuned) else final

    label = MODEL_LABELS.get(best_name, best_name)
    for row in leaderboard:
        row["requires_gpu"] = row["model"] == foundation.MODEL
    result: dict = {
        "task": task, "primary_metric": primary, "leaderboard": leaderboard, "best_model": best_name,
        "model_in_use": best_name, "best_scoring_model": best_scoring,
        "model_in_use_note": None if best_name == best_scoring else
        f"TabICL scored best but needs the GPU backend; results below describe {label}, the best model this computer can run.",
        "model_note": None if best_name == best_scoring else
        f"What-if uses {label} because the deep-learning model needs the GPU backend",
        "tied_with": tied_with, "baseline_model": BASELINE, "weak_model": bool(weak),
        "validation": validation.payload(rows_without_time),
        "engine": foundation.engine_info(), "skipped_models": skipped,
        "tuned": {row["model"]: row["tuned"] for row in leaderboard if row["model"] != BASELINE},
        "tuning": {row["model"]: {"tuned": row["tuned"], "rows": row["tuning_rows"], "reason": row["tuning_note"]}
                   for row in leaderboard if row["model"] != BASELINE},
        "importance": _importance(held, X_ho, y_ho, task), "sample_capped": sample_capped, "rows_used": int(len(X)),
        "fit_summary": {k: best_row[k] for k in ("fit", "train", "gap", "gap_reliable", "unstable")},
        "diagnostic_metric": "mae" if skewed else primary,
    }
    if skewed:
        result["fit_summary"].update(train_mae=best_row["train_mae"], cv_mae=best_row["cv_mae"])
    if time.monotonic() - started > LC_BUDGET_SECONDS:  # the curve is the most expendable part of a slow run
        result["learning_curve"], result["learning_curve_skipped"] = None, LC_SLOW
    else:
        result["learning_curve"], result["learning_curve_skipped"] = _learning_curve(
            clone(final_pipe), X, y, task, validation, mae=skewed)
    top2 = sum(i["share"] for i in result["importance"][:2])
    result["suspiciously_good"] = bool(
        best_score >= SUSPICIOUS_SCORE or (best_score >= SUSPICIOUS_SCORE_CONCENTRATED and top2 >= CONCENTRATION))
    _add_conformal(result, task, best_folds, splits, X, y, held, X_ho, y_ho, log_target, hold_idx)
    if task == "regression":
        result["skewed_target"] = skewed
        result["target_transform"] = "log1p" if log_target else None
        base_mae = baseline_row["metrics"]["mae"]["mean"]
        best_mae = best_row["metrics"]["mae"]["mean"]
        result["mae_improvement_vs_baseline"] = float(1 - best_mae / base_mae) if base_mae > 0 else None
        result["holdout_points"] = _holdout_points(y_ho.to_numpy(dtype=float), np.asarray(predicted, dtype=float))
    else:
        result["imbalanced"] = imbalanced
        result["minority_share"] = minority_share
        labels = sorted(y.unique().tolist())
        result["classes"] = labels
        result["confusion_matrix"] = {
            "labels": labels, "counts": confusion_matrix(y_ho, predicted, labels=labels).astype(int).tolist(),
        }
    return clean(result), final_pipe
