"""Cross-conformal (out-of-fold) prediction ranges from the recommended model's cross-validation folds.

Regression: a 90% range around each prediction (symmetric, or multiplicative for log1p models). Classification: the
smallest set of classes that contains the true one about 90% of the time. Calibration uses the rows that the same
validation splitter scored while they were held out, so the range reflects error on unseen rows.
"""
import numpy as np

LEVEL = 0.9
MIN_CALIBRATION_ROWS = 50
UNAVAILABLE = "Not enough data to estimate a reliable range"


def oof_predictions(fold_models: list, splits: list, X, y, task: str, exclude=None):
    """(true values, predictions or class probabilities) for the rows that were a test fold at least once, from the
    per-fold fitted models, minus the positions in `exclude` (the holdout, so calibration never sees the rows the
    shown coverage is measured on). None when a fold model's class list differs from the data's."""
    rows, preds = [], []
    classes = sorted(y.unique().tolist())
    for model, (_, test) in zip(fold_models, splits):
        if task == "classification":
            if list(model.classes_) != classes:
                return None
            preds.append(np.asarray(model.predict_proba(X.iloc[test])))
        else:
            preds.append(np.asarray(model.predict(X.iloc[test]), dtype=float))
        rows.append(np.asarray(test))
    idx, preds = np.concatenate(rows), np.concatenate(preds)
    keep = ~np.isin(idx, np.asarray(exclude if exclude is not None else [], dtype=int))
    return y.to_numpy()[idx[keep]], preds[keep]


def _quantile(scores: np.ndarray) -> float:
    n = len(scores)
    level = min(1.0, np.ceil((n + 1) * LEVEL) / n)  # finite-sample correction
    return float(np.quantile(scores, level, method="higher"))


def _log(values) -> np.ndarray:
    return np.log1p(np.clip(np.asarray(values, dtype=float), 0, None))


def regression_range(pred, q: float, kind: str) -> tuple[np.ndarray, np.ndarray]:
    """(low, high) around each prediction; the log kind widens multiplicatively and never goes below zero."""
    pred = np.asarray(pred, dtype=float)
    if kind == "log":
        # the target is non-negative (that is why it is on a log scale), so the lower end is clipped at zero
        return np.clip(np.expm1(_log(pred) - q), 0, None), np.expm1(_log(pred) + q)
    return pred - q, pred + q


def likely_classes(probs, classes: list, threshold: float) -> list:
    """Classes whose 1 - p is within the threshold, most probable first; always at least the top class."""
    order = np.argsort(-np.asarray(probs), kind="stable")
    chosen = [classes[i] for i in order if 1 - probs[i] <= threshold]
    return chosen or [classes[int(order[0])]]


def calibrate_regression(y_true, pred, log: bool) -> dict | None:
    if len(y_true) < MIN_CALIBRATION_ROWS:
        return None
    y_true, pred = np.asarray(y_true, dtype=float), np.asarray(pred, dtype=float)
    scores = np.abs(_log(y_true) - _log(pred)) if log else np.abs(y_true - pred)
    return {"level": LEVEL, "kind": "log" if log else "symmetric", "q": _quantile(scores)}


def calibrate_classification(y_true, probs, classes: list) -> dict | None:
    if len(y_true) < MIN_CALIBRATION_ROWS:
        return None
    col = {c: i for i, c in enumerate(classes)}
    true_p = probs[np.arange(len(y_true)), [col[v] for v in y_true]]
    return {"level": LEVEL, "threshold": _quantile(1 - true_p)}


def _two_significant(value: float) -> float:
    return float(f"{value:.1e}") if value == value and value != 0 else float(value)


def example_range(params: dict, pred) -> dict:
    """A worked example for the UI: the median held-out prediction (2 significant figures) and the range around it,
    computed exactly like the range of a real prediction."""
    estimate = _two_significant(float(np.median(np.asarray(pred, dtype=float))))
    low, high = regression_range([estimate], params["q"], params["kind"])
    return {"example_estimate": estimate, "example_low": float(low[0]), "example_high": float(high[0])}


def holdout_regression(params: dict, y_ho, pred) -> dict:
    low, high = regression_range(pred, params["q"], params["kind"])
    y_ho = np.asarray(y_ho, dtype=float)
    return {**params, "holdout_coverage": float(np.mean((y_ho >= low) & (y_ho <= high))),
            "holdout_avg_width": float(np.mean(high - low)), **example_range(params, pred)}


def holdout_classification(params: dict, y_ho, probs, classes: list) -> dict:
    sets = [likely_classes(p, classes, params["threshold"]) for p in probs]
    covered = [v in s for v, s in zip(y_ho, sets)]
    return {**params, "holdout_coverage": float(np.mean(covered)),
            "avg_set_size": float(np.mean([len(s) for s in sets]))}
