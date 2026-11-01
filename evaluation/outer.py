"""The harness's own 80/20 split and the scoring of the returned model on the 20% the app never saw."""
import numpy as np
import pandas as pd
from sklearn.metrics import f1_score, mean_absolute_error, r2_score, roc_auc_score
from sklearn.model_selection import GroupShuffleSplit, train_test_split

from app.models import conformal
from app.models.features import _labels, _target, imputed_target_mask
from app.models.targets import target_task
from app.pipeline.clean import blank_to_nan, coerce_types
from evaluation.spec import DatasetSpec
from evaluation.summary import gain

OUTER_SEED = 2024
TEST_SHARE = 0.2


def _take(raw: pd.DataFrame, positions) -> pd.DataFrame:
    return raw.iloc[np.sort(np.asarray(positions))]  # original row order and index labels kept


def split_outer(raw: pd.DataFrame, spec: DatasetSpec, seed: int = OUTER_SEED) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(train_raw, test_raw). Time spec: the latest 20% (by `time_column`) is the test part. Group spec: whole
    entities go to one side. Otherwise stratified (classification) or random."""
    n = len(raw)
    positions = np.arange(n)
    if spec.time_column:
        times = pd.to_datetime(raw[spec.time_column], errors="coerce", format="mixed")
        order = np.argsort(times.to_numpy(), kind="stable")
        missing = times.iloc[order].isna().to_numpy()
        order = np.concatenate([order[missing], order[~missing]])  # rows without a date stay on the training side
        cut = n - int(round(n * TEST_SHARE))
        return _take(raw, order[:cut]), _take(raw, order[cut:])
    if spec.group_column:
        groups = raw[spec.group_column].astype(object)
        groups = groups.where(groups.notna(), pd.Series([f"__missing_{i}" for i in range(n)], index=raw.index))
        splitter = GroupShuffleSplit(n_splits=1, test_size=TEST_SHARE, random_state=seed)
        train, test = next(splitter.split(positions, groups=groups.astype(str)))
        return _take(raw, train), _take(raw, test)
    strat = None
    if spec.task == "classification":
        labels = raw[spec.target].astype(object).where(raw[spec.target].notna(), "__missing__").astype(str)
        strat = labels if labels.value_counts().min() >= 2 else None
    train, test = train_test_split(positions, test_size=TEST_SHARE, random_state=seed, stratify=strat)
    return _take(raw, train), _take(raw, test)


def training_target(cleaned: pd.DataFrame, raw: pd.DataFrame, columns: dict, target: str) -> pd.Series:
    """The target values the app trained on (a real, not filled-in, target), for the simple-guess baseline."""
    y = _target(cleaned, target, target_task(columns[target]))
    return y[y.notna() & ~imputed_target_mask(cleaned, raw, columns, target)]


def _date_part(frame: pd.DataFrame, name: str, columns: dict) -> pd.Series | None:
    for suffix, attr in (("_month", "month"), ("_dayofweek", "dayofweek")):
        base = name[: -len(suffix)] if name.endswith(suffix) else None
        if base and base in frame.columns and columns.get(base, {}).get("type") == "datetime":
            t = frame[base]
            t = t if pd.api.types.is_datetime64_any_dtype(t) else pd.to_datetime(t, errors="coerce")
            return getattr(t.dt, attr).astype(float)
    return None


def test_matrix(test_raw: pd.DataFrame, payload: dict, columns: dict) -> tuple[pd.DataFrame, pd.Series]:
    """(X, y) for the unseen rows, using only the column types of the training profile. Values are coerced to those
    types; nothing is imputed or fitted on these rows (missing cells stay missing for the model's own imputers, which
    were fitted on training rows). Rows whose target is missing are dropped."""
    target, task = payload["target"], payload["task"]
    frame, _, _ = coerce_types(blank_to_nan(test_raw, columns), columns)
    cols = {}
    for item in payload["feature_schema"]["inputs"]:
        name = item["name"]
        if name in frame.columns:
            if item["kind"] == "numeric":
                num = pd.to_numeric(frame[name], errors="coerce").astype(float)
                cols[name] = num.where(np.isfinite(num))
            else:
                cols[name] = _labels(frame[name])
        else:
            part = _date_part(frame, name, columns)
            cols[name] = part if part is not None else pd.Series(np.nan, index=frame.index)
    X = pd.DataFrame(cols, index=frame.index)
    if task == "regression":
        y = pd.to_numeric(frame[target], errors="coerce").astype(float)
        y = y.where(np.isfinite(y))
    else:
        y = _labels(frame[target])
    keep = y.notna()
    return X[keep].reset_index(drop=True), y[keep].reset_index(drop=True)


def _finite(value) -> float | None:
    return float(value) if value is not None and np.isfinite(value) else None


def score_outer(payload: dict, pipeline, test_raw: pd.DataFrame, columns: dict, spec: DatasetSpec, *,
                train_y: pd.Series) -> dict:
    """The `outer` field of a RunRecord: the returned model's score on rows it never saw, the simple guess scored the
    same way (training mean / majority class), and the coverage of the app's own 90% range on these rows."""
    X, y = test_matrix(test_raw, payload, columns)
    if len(y) == 0:
        raise ValueError("the outer test part has no rows with a target")
    task, skewed = payload["task"], bool(payload.get("skewed_target", False))
    params = (payload.get("model_record", {}).get("metrics", {}) or {}).get("conformal")
    pred = pipeline.predict(X)
    out = {"n_test": int(len(y)), "mae": None, "baseline_mae": None, "auc": None, "coverage": None}
    if task == "regression":
        guess = np.full(len(y), float(train_y.mean()))
        out.update(score=r2_score(y, pred), baseline_score=r2_score(y, guess), mae=mean_absolute_error(y, pred),
                   baseline_mae=mean_absolute_error(y, guess))
        if params:
            out["coverage"] = conformal.holdout_regression(params, y.to_numpy(), pred)["holdout_coverage"]
    else:
        classes = list(pipeline.classes_)
        majority = train_y.value_counts().idxmax()
        out.update(score=f1_score(y, pred, labels=classes, average="macro", zero_division=0),
                   baseline_score=f1_score(y, np.full(len(y), majority), labels=classes, average="macro",
                                           zero_division=0))
        probs = np.asarray(pipeline.predict_proba(X))
        if len(classes) == 2 and y.nunique() == 2:
            out["auc"] = roc_auc_score((y == classes[1]).astype(int), probs[:, 1])
        if params:
            out["coverage"] = conformal.holdout_classification(params, y.to_numpy(), probs, classes)["holdout_coverage"]
    out["gain"] = gain(task, skewed, out["score"], out["baseline_score"], out["mae"] or 0.0, out["baseline_mae"] or 0.0)
    return {k: (_finite(v) if isinstance(v, (float, np.floating)) else v) for k, v in out.items()}
