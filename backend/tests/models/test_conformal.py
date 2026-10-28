import json

import numpy as np
import pandas as pd
import pytest

from app.models import conformal
from app.models.train import train_and_select
from app.models.validation import Validation


def frame(n, seed=0):
    rng = np.random.default_rng(seed)
    return pd.DataFrame({"a": rng.normal(size=n), "b": rng.normal(size=n), "grp": rng.choice(["x", "y", "z"], n)}), rng


def test_symmetric_interval_covers_about_ninety_percent():
    X, rng = frame(1500)
    y = pd.Series(X["a"] * 3 + (X["grp"] == "x") + rng.normal(scale=1.5, size=len(X)))
    res, _ = train_and_select(X, y, "regression")
    iv = res["interval"]
    assert iv["kind"] == "symmetric" and iv["level"] == 0.9 and iv["q"] > 0
    assert 0.86 <= iv["holdout_coverage"] <= 0.94 and iv["holdout_avg_width"] > 0
    assert 2 * iv["q"] == pytest.approx(iv["holdout_avg_width"]) and res["range_unavailable_reason"] is None
    json.dumps(res, allow_nan=False)


def test_log_target_interval_is_asymmetric_and_covers():
    X, rng = frame(1500, seed=1)
    y = pd.Series(np.exp(1.5 + 0.8 * X["a"] + rng.normal(scale=0.5, size=len(X))))
    res, _ = train_and_select(X, y, "regression")
    assert res["target_transform"] == "log1p"
    iv = res["interval"]
    assert iv["kind"] == "log" and 0.85 <= iv["holdout_coverage"] <= 0.95
    low, high = conformal.regression_range([1.0, 20.0], iv["q"], "log")
    assert (low >= 0).all() and (high[1] - 20.0) > (20.0 - low[1])  # wider above than below
    json.dumps(res, allow_nan=False)


def test_classification_set_covers_and_reports_size():
    X, rng = frame(1500, seed=2)
    y = pd.Series(np.where(X["a"] + rng.normal(scale=1.0, size=len(X)) > 0, "late", "on_time"))
    res, _ = train_and_select(X, y, "classification")
    ps = res["prediction_set"]
    assert ps["level"] == 0.9 and 0.82 <= ps["holdout_coverage"] <= 0.95 and 1 <= ps["avg_set_size"] <= 2
    assert ps["avg_set_size"] > 1.0  # noisy labels: some rows need both classes
    json.dumps(res, allow_nan=False)


def test_time_validation_calibrates_on_rows_that_were_tested():
    X, rng = frame(1200, seed=3)
    y = pd.Series(X["a"] * 2 + rng.normal(scale=1.0, size=len(X)))
    validation = Validation("time", "regression", "when", "r", np.arange(len(X)))
    res, _ = train_and_select(X, y, "regression", validation)
    assert res["validation"]["kind"] == "time" and res["interval"]["holdout_coverage"] > 0.8


def test_too_few_calibration_rows_omits_the_range():
    X, rng = frame(40, seed=4)
    y = pd.Series(X["a"] + rng.normal(size=len(X)))
    res, _ = train_and_select(X, y, "regression")
    assert res["interval"] is None
    assert res["range_unavailable_reason"] == "Not enough data to estimate a reliable range"


def test_likely_classes_always_has_the_top_class():
    assert conformal.likely_classes(np.array([0.5, 0.5]), ["a", "b"], 0.1) == ["a"]
    assert conformal.likely_classes(np.array([0.6, 0.4]), ["a", "b"], 0.7) == ["a", "b"]


def test_log_range_never_goes_below_zero_for_small_predictions():
    low, high = conformal.regression_range([0.5, 2.0], 1.5, "log")
    assert (low >= 0).all() and (high > low).all()


def test_calibration_rows_exclude_the_holdout(monkeypatch):
    seen = {}
    real = conformal.oof_predictions

    def spy(*args, **kwargs):
        truth, preds = real(*args, **kwargs)
        seen["rows"], seen["exclude"] = len(truth), kwargs.get("exclude")
        return truth, preds

    monkeypatch.setattr(conformal, "oof_predictions", spy)
    X, rng = frame(600, seed=5)
    y = pd.Series(X["a"] * 2 + rng.normal(size=len(X)))
    res, _ = train_and_select(X, y, "regression")
    assert res["interval"] is not None
    assert seen["exclude"] is not None and len(seen["exclude"]) == 120  # the 20% holdout
    assert seen["rows"] <= 600 - 120


def test_oof_predictions_drop_excluded_positions():
    class Const:
        classes_ = None

        def predict(self, X):
            return np.zeros(len(X))

    X = pd.DataFrame({"a": np.arange(10.0)})
    y = pd.Series(np.arange(10.0))
    splits = [(np.arange(0, 5), np.arange(5, 8)), (np.arange(0, 8), np.arange(8, 10))]
    truth, pred = conformal.oof_predictions([Const(), Const()], splits, X, y, "regression", exclude=[6, 9])
    assert truth.tolist() == [5.0, 7.0, 8.0] and len(pred) == 3
