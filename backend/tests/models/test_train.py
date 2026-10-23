import json
import math

import numpy as np
import pandas as pd

from app.models.train import train_and_select


def frame(n=600, seed=0, signal=True):
    rng = np.random.default_rng(seed)
    X = pd.DataFrame({"a": rng.normal(size=n), "b": rng.normal(size=n), "grp": rng.choice(["x", "y", "z"], n)})
    if signal:
        y = X["a"] * 2 + (X["grp"] == "x") * 1.5 + rng.normal(scale=1.5, size=n)
    else:
        y = pd.Series(rng.normal(size=n))
    return X, y


def test_regression_leaderboard_and_honest_baseline():
    X, y = frame()
    res, pipe = train_and_select(X, y, "regression")
    assert {r["model"] for r in res["leaderboard"]} == {"baseline", "linear", "random_forest", "gradient_boosting", "catboost"}
    base = next(r for r in res["leaderboard"] if r["model"] == "baseline")
    assert abs(base["metrics"]["r2"]["mean"]) < 0.05
    assert res["best_model"] != "baseline" and res["weak_model"] is False and res["suspiciously_good"] is False
    assert all(math.isfinite(m["mean"]) and math.isfinite(m["std"])
               for r in res["leaderboard"] for m in r["metrics"].values())
    assert res["importance"][0]["feature"] == "a" and abs(sum(i["share"] for i in res["importance"]) - 1) < 1e-6
    assert 0 < len(res["holdout_points"]) <= 500 and res["sample_capped"] is False
    assert len(pipe.predict(X.iloc[:3])) == 3
    json.dumps(res, allow_nan=False)


def test_weak_model_flag_for_pure_noise():
    X, y = frame(signal=False)
    res, _ = train_and_select(X, y, "regression")
    assert res["weak_model"] is True


def test_classification_metrics_and_confusion_matrix():
    X, _ = frame()
    noise = np.random.default_rng(1).normal(scale=0.3, size=len(X))
    y = pd.Series(np.where(X["a"] + noise > 0, "late", "on_time"))
    res, pipe = train_and_select(X, y, "classification")
    assert res["primary_metric"] == "f1_macro" and res["classes"] == ["late", "on_time"]
    assert "roc_auc" in res["leaderboard"][0]["metrics"]
    cm = res["confusion_matrix"]
    assert cm["labels"] == ["late", "on_time"] and sum(map(sum, cm["counts"])) == 120  # 20% holdout
    assert "holdout_points" not in res and res["weak_model"] is False
    assert set(pipe.predict(X.iloc[:5])) <= {"late", "on_time"}


def test_multiclass_has_no_auc():
    rng = np.random.default_rng(5)
    X = pd.DataFrame({"a": rng.normal(size=600)})
    y = pd.Series(pd.cut(X["a"], [-9, -0.5, 0.5, 9], labels=["lo", "mid", "hi"]).astype(str))
    res, _ = train_and_select(X, y, "classification")
    assert all("roc_auc" not in r["metrics"] for r in res["leaderboard"])


def test_does_not_mutate_inputs():
    X, y = frame()
    X0, y0 = X.copy(), y.copy()
    train_and_select(X, y, "regression")
    pd.testing.assert_frame_equal(X, X0)
    pd.testing.assert_series_equal(y, y0)
