import json

import numpy as np
import pandas as pd
import pytest
from sklearn.datasets import load_breast_cancer, load_diabetes
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.model_selection import KFold, cross_validate
from sklearn.pipeline import Pipeline

from app.models import train
from app.models.validation import shuffled_validation
from app.models.train import MAE_GAP_MIN_VS_BASELINE, _candidates, _diagnose, _preprocessor, fit_label, fit_label_mae, train_and_select


def row(name, mean, std, train_score):
    return {"model": name, "metrics": {"r2": {"mean": mean, "std": std}}, "train_score": train_score}


def test_regularised_boosting_overfits_less_than_default():
    rng = np.random.default_rng(3)
    X = pd.DataFrame({"a": rng.normal(size=300), "b": rng.normal(size=300), "c": rng.normal(size=300)})
    y = pd.Series(X["a"] + rng.normal(scale=2.0, size=300))
    cv = KFold(5, shuffle=True, random_state=42)

    def gap(model):
        pipe = Pipeline([("prep", _preprocessor(X, False, True)), ("model", model)])
        s = cross_validate(pipe, X, y, cv=cv, scoring="r2", return_train_score=True)
        return s["train_score"].mean() - s["test_score"].mean()

    default_gap = gap(HistGradientBoostingRegressor(random_state=42))
    tuned = _candidates("regression", X)["gradient_boosting"].named_steps["model"]
    assert default_gap > 0.25
    assert gap(tuned) < default_gap


def test_imbalanced_binary_gets_class_weights_and_beats_baseline():
    rng = np.random.default_rng(0)
    n = 1000
    a = rng.normal(size=n)
    y = pd.Series(np.where(a > 1.645, "late", "on_time"))  # about 5% late, perfectly separable on `a`
    X = pd.DataFrame({"a": a, "b": rng.normal(size=n)})
    res, _ = train_and_select(X, y, "classification")
    assert res["imbalanced"] is True and 0.03 < res["minority_share"] < 0.07
    models = _candidates("classification", X, imbalanced=True)
    assert models["linear"].named_steps["model"].class_weight == "balanced"
    assert models["gradient_boosting"].named_steps["model"].estimator.class_weight == "balanced"
    assert models["random_forest"].named_steps["model"].class_weight == "balanced_subsample"
    best = next(r for r in res["leaderboard"] if r["model"] == res["best_model"])
    base = next(r for r in res["leaderboard"] if r["model"] == "baseline")
    assert best["metrics"]["f1_macro"]["mean"] > base["metrics"]["f1_macro"]["mean"] + 0.2
    assert "balanced_accuracy" in best["metrics"] and "accuracy" in best["metrics"] and "roc_auc" in best["metrics"]
    assert res["primary_metric"] == "f1_macro"


def test_balanced_classes_are_not_weighted():
    X = pd.DataFrame({"a": np.random.default_rng(1).normal(size=400)})
    y = pd.Series(np.where(X["a"] > 0, "x", "y"))
    res, _ = train_and_select(X, y, "classification")
    assert res["imbalanced"] is False and res["minority_share"] > 0.4


def test_many_balanced_classes_are_not_called_imbalanced():
    rng = np.random.default_rng(2)
    X = pd.DataFrame({"a": rng.normal(size=800)})
    y = pd.Series(pd.qcut(X["a"], 4, labels=["q1", "q2", "q3", "q4"]).astype(str))
    res, _ = train_and_select(X, y, "classification")
    assert res["imbalanced"] is False


def test_skewed_target_uses_log_transform_and_lowers_error():
    rng = np.random.default_rng(4)
    n = 800
    X = pd.DataFrame({"a": rng.normal(size=n), "b": rng.normal(size=n)})
    y = pd.Series(np.exp(1.2 * X["a"] + rng.normal(scale=0.5, size=n)))
    res, pipe = train_and_select(X, y, "regression")
    assert res["target_transform"] == "log1p" and res["skewed_target"] is True
    assert (pipe.predict(X.iloc[:50]) >= 0).all()  # back on the original scale
    cv = KFold(5, shuffle=True, random_state=42)

    def mae(log_target):
        pipe = _candidates("regression", X, log_target=log_target)["random_forest"]
        return -cross_validate(pipe, X, y, cv=cv, scoring="neg_mean_absolute_error")["test_score"].mean()

    assert mae(True) < mae(False)
    best = next(r for r in res["leaderboard"] if r["model"] == res["best_model"])
    base = next(r for r in res["leaderboard"] if r["model"] == "baseline")
    assert res["mae_improvement_vs_baseline"] == pytest.approx(1 - best["metrics"]["mae"]["mean"] / base["metrics"]["mae"]["mean"])
    assert 0 < res["mae_improvement_vs_baseline"] < 1
    assert all(r["gap_reliable"] is True for r in res["leaderboard"])
    assert res["diagnostic_metric"] == "mae" and res["fit_summary"]["gap_reliable"] is True
    for r in res["leaderboard"]:  # diagnostics are on typical error, relative gap
        assert r["train_mae"] > 0 and r["cv_mae"] == r["metrics"]["mae"]["mean"]
        assert r["gap"] == pytest.approx((r["cv_mae"] - r["train_mae"]) / r["cv_mae"])
    assert res["learning_curve"]["metric"] == "mae" and all(v > 0 for v in res["learning_curve"]["cv"])
    assert res["fit_summary"]["train_mae"] > 0
    json.dumps(res, allow_nan=False)


def test_log_transform_skips_the_linear_model():
    X = pd.DataFrame({"a": np.arange(50.0)})
    models = _candidates("regression", X, log_target=True)
    assert type(models["linear"].named_steps["model"]).__name__ == "Ridge"
    for name in ("random_forest", "gradient_boosting"):
        assert type(models[name].named_steps["model"]).__name__ == "TransformedTargetRegressor"
    assert type(models["baseline"].named_steps["model"]).__name__ == "DummyRegressor"


def test_negative_skewed_target_is_not_log_transformed():
    rng = np.random.default_rng(6)
    X = pd.DataFrame({"a": rng.normal(size=500)})
    y = pd.Series(np.exp(X["a"]) - 2 + rng.normal(scale=0.1, size=500))  # skewed but has negatives
    res, _ = train_and_select(X, y, "regression")
    assert res["skewed_target"] is True and res["target_transform"] is None
    assert res["diagnostic_metric"] == "mae"  # still diagnosed on MAE


def test_symmetric_target_has_no_transform():
    X = pd.DataFrame({"a": np.random.default_rng(7).normal(size=300)})
    res, _ = train_and_select(X, X["a"] * 2 + 10, "regression")
    assert res["skewed_target"] is False and res["target_transform"] is None
    assert res["fit_summary"]["gap_reliable"] is True and res["diagnostic_metric"] == "r2"
    assert "train_mae" not in res["leaderboard"][0] and res["learning_curve"]["metric"] == "score"


def test_fit_label_thresholds():
    assert fit_label(0.52, 0.0, 0.05) == "good"
    assert fit_label(0.52, 0.0, 0.10) == "good"
    assert fit_label(0.52, 0.0, 0.11) == "overfitting"
    assert fit_label(0.52, 0.0, 0.25) == "overfitting"
    assert fit_label(0.52, 0.0, 0.26) == "overfitting_severe"
    assert fit_label(0.04, 0.0, 0.9) == "no_signal"  # memorising noise is still "no signal"
    assert fit_label(0.05, 0.0, 0.0) == "good"


def test_fit_label_mae_thresholds():
    big = 0.5  # gap vs the simple guess's error, well above MAE_GAP_MIN_VS_BASELINE
    assert fit_label_mae(0.5, 0.30, big) == "good"
    assert fit_label_mae(0.5, 0.31, big) == "overfitting"
    assert fit_label_mae(0.5, 0.50, big) == "overfitting"
    assert fit_label_mae(0.5, 0.51, big) == "overfitting_severe"
    assert fit_label_mae(0.09, 0.9, big) == "no_signal"
    assert fit_label_mae(0.10, 0.0, big) == "good"
    assert fit_label_mae(0.5, -0.2, big) == "good"  # better on unseen rows than on training rows


def test_fit_label_mae_ignores_a_gap_that_is_tiny_next_to_the_simple_guess():
    assert MAE_GAP_MIN_VS_BASELINE == 0.05
    # relative gap 0.9 (held-out 0.08 vs training 0.05 would be 0.375) but the gap is under 5% of the guess's error
    assert fit_label_mae(0.96, 0.9, 0.049) == "good"
    assert fit_label_mae(0.96, 0.9, 0.051) == "overfitting_severe"
    assert fit_label_mae(0.96, 0.4, 0.049) == "good"
    assert fit_label_mae(0.96, 0.4, 0.051) == "overfitting"


def test_diagnose_near_perfect_model_is_not_called_overfitting():
    board = [mae_row("baseline", 2.19, 2.19), mae_row("catboost", 0.08, 0.05)]  # relative gap 0.375, gap/guess 1.4%
    _diagnose(board, "r2", skewed=True)
    assert board[1]["gap"] == pytest.approx(0.375) and board[1]["fit"] == "good"


def mae_row(name, cv_mae, train_mae):
    r = row(name, 0.3, 0.3, 0.2)
    r["metrics"]["mae"] = {"mean": cv_mae, "std": 1.0}
    r["train_mae"] = train_mae
    return r


def test_diagnose_skewed_uses_mae():
    board = [mae_row("baseline", 100.0, 100.0), mae_row("linear", 80.0, 70.0), mae_row("random_forest", 40.0, 20.0),
             mae_row("gradient_boosting", 40.0, 15.0), mae_row("x", 95.0, 10.0)]
    _diagnose(board, "r2", skewed=True)
    by = {r["model"]: r for r in board}
    assert by["linear"]["fit"] == "good" and by["linear"]["gap"] == pytest.approx(0.125)
    assert by["x"]["fit"] == "no_signal"  # only 5% better than the simple guess, whatever its gap
    assert by["random_forest"]["fit"] == "overfitting" and by["random_forest"]["gap"] == pytest.approx(0.5)
    assert by["gradient_boosting"]["fit"] == "overfitting_severe"
    assert all(r["gap_reliable"] for r in board) and by["baseline"]["fit"] is None


def test_diagnose_adds_train_gap_fit_and_unstable():
    board = [row("baseline", 0.0, 0.0, 0.0), row("linear", 0.5, 0.2, 0.55), row("gradient_boosting", 0.4, 0.05, 0.9)]
    _diagnose(board, "r2", skewed=False)
    by = {r["model"]: r for r in board}
    assert by["baseline"]["fit"] is None
    assert by["linear"]["unstable"] is True and by["linear"]["fit"] == "good" and "train_score" not in by["linear"]
    assert by["linear"]["gap"] == pytest.approx(0.05) and by["linear"]["train"] == 0.55
    assert by["gradient_boosting"]["unstable"] is False and by["gradient_boosting"]["fit"] == "overfitting_severe"


def test_leaderboard_rows_carry_diagnostics():
    rng = np.random.default_rng(0)
    X = pd.DataFrame({"a": rng.normal(size=400), "b": rng.normal(size=400)})
    res, _ = train_and_select(X, X["a"] * 2 + rng.normal(size=400), "regression")
    for r in res["leaderboard"]:
        assert {"train", "gap", "fit", "unstable", "gap_reliable"} <= r.keys()
    assert res["fit_summary"]["fit"] == next(r for r in res["leaderboard"] if r["model"] == res["best_model"])["fit"]


def test_learning_curve_shape_and_rule():
    rng = np.random.default_rng(0)
    X = pd.DataFrame({"a": rng.normal(size=500), "b": rng.normal(size=500)})
    res, _ = train_and_select(X, X["a"] * 2 + rng.normal(size=500), "regression")
    lc = res["learning_curve"]
    assert res["learning_curve_skipped"] is None
    assert len(lc["sizes"]) == len(lc["train"]) == len(lc["cv"]) == 4
    assert lc["sizes"] == sorted(lc["sizes"]) and isinstance(lc["more_data_helps"], bool)
    expected = (lc["cv"][-1] - lc["cv"][-2]) > 0.01 and (lc["train"][-1] - lc["cv"][-1]) > 0.05
    assert lc["more_data_helps"] is expected and lc["metric"] == "score"


def test_learning_curve_mae_rule(monkeypatch):
    calls = {}

    def fake(est, X, y, train_sizes, cv, groups, shuffle, random_state, scoring, n_jobs, error_score):
        assert shuffle is True and random_state == 42
        calls["scoring"] = scoring
        sizes = np.array([10, 30, 60, 100])
        return sizes, -np.array([[10.0] * 3, [12.0] * 3, [12.0] * 3, [12.0] * 3]), -np.array([[40.0] * 3, [30.0] * 3, [25.0] * 3, [20.0] * 3])

    monkeypatch.setattr(train, "learning_curve", fake)
    X = pd.DataFrame({"a": range(50)})
    lc, _ = train._learning_curve(_candidates("regression", X)["linear"], X, pd.Series(np.arange(50.0)), "regression",
                                 shuffled_validation("regression"), mae=True)
    assert calls["scoring"] == "neg_mean_absolute_error"
    assert lc["train"] == [10.0, 12.0, 12.0, 12.0] and lc["cv"] == [40.0, 30.0, 25.0, 20.0]
    assert lc["more_data_helps"] is True  # CV error fell 20% on the last step and is still above 1.3 x training error
    assert lc["metric"] == "mae"


def test_learning_curve_skipped_above_row_limit(monkeypatch):
    monkeypatch.setattr(train, "LC_MAX_ROWS", 100)
    rng = np.random.default_rng(0)
    X = pd.DataFrame({"a": rng.normal(size=300)})
    res, _ = train_and_select(X, X["a"] + rng.normal(size=300), "regression")
    assert res["learning_curve"] is None and "Skipped" in res["learning_curve_skipped"]
    assert train.LC_MAX_ROWS == 100 and train.LC_SIZES == [0.1, 0.3, 0.6, 1.0]


def test_diabetes_correctness_anchor():
    data = load_diabetes(as_frame=True)
    res, _ = train_and_select(data.data, data.target, "regression")
    best = next(r for r in res["leaderboard"] if r["model"] == res["best_model"])
    assert 0.40 <= best["metrics"]["r2"]["mean"] <= 0.55


def test_breast_cancer_correctness_anchor():
    data = load_breast_cancer(as_frame=True)
    res, _ = train_and_select(data.data, data.target, "classification")
    best = next(r for r in res["leaderboard"] if r["model"] == res["best_model"])
    assert best["metrics"]["accuracy"]["mean"] >= 0.94


def test_learning_curve_is_shuffled_so_sorted_uploads_still_work():
    rng = np.random.default_rng(0)
    n = 600
    X = pd.DataFrame({"a": rng.normal(size=n), "b": rng.normal(size=n)})
    y = X["a"] * 2 + rng.normal(size=n)
    shuffled, _ = train_and_select(X, y, "regression")
    order = np.argsort(y.to_numpy())
    srt, _ = train_and_select(X.iloc[order].reset_index(drop=True), y.iloc[order].reset_index(drop=True), "regression")
    assert srt["learning_curve"] is not None and len(srt["learning_curve"]["cv"]) == 4
    assert srt["learning_curve"]["cv"][-1] == pytest.approx(shuffled["learning_curve"]["cv"][-1], abs=0.1)


def test_learning_curve_for_classification_sorted_by_class():
    rng = np.random.default_rng(1)
    n = 600
    X = pd.DataFrame({"a": rng.normal(size=n)})
    y = pd.Series(np.where(X["a"] + rng.normal(scale=0.5, size=n) > 0, "late", "on_time"))
    order = np.argsort(y.to_numpy(), kind="stable")
    shuffled, _ = train_and_select(X, y, "classification")
    srt, _ = train_and_select(X.iloc[order].reset_index(drop=True), y.iloc[order].reset_index(drop=True), "classification")
    assert srt["learning_curve"] is not None
    assert srt["learning_curve"]["cv"][-1] == pytest.approx(shuffled["learning_curve"]["cv"][-1], abs=0.1)


def test_a_failing_learning_curve_never_fails_the_run(monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(train, "learning_curve", boom)
    rng = np.random.default_rng(0)
    X = pd.DataFrame({"a": rng.normal(size=200)})
    res, pipe = train_and_select(X, X["a"] + rng.normal(size=200), "regression")
    assert res["learning_curve"] is None and res["learning_curve_skipped"] == "Learning curve could not be computed"
    assert len(pipe.predict(X.iloc[:2])) == 2


def skewed_frame(signal=True, n=800, seed=4):
    rng = np.random.default_rng(seed)
    X = pd.DataFrame({"a": rng.normal(size=n), "b": rng.normal(size=n)})
    y = np.exp((1.2 * X["a"] if signal else 0) + rng.normal(scale=0.5 if signal else 1.0, size=n))
    return X, pd.Series(y)


def test_skewed_target_picks_the_lowest_mae_and_ranks_by_it():
    X, y = skewed_frame()
    res, _ = train_and_select(X, y, "regression")
    maes = [r["metrics"]["mae"]["mean"] for r in res["leaderboard"]]
    assert maes == sorted(maes)  # lowest error first
    real = [r for r in res["leaderboard"] if r["model"] != "baseline"]
    assert res["best_model"] == real[0]["model"] == min(real, key=lambda r: r["metrics"]["mae"]["mean"])["model"]
    assert res["weak_model"] is False


def test_skewed_noise_target_is_weak_by_mae_improvement():
    X, y = skewed_frame(signal=False)
    res, _ = train_and_select(X, y, "regression")
    assert res["skewed_target"] is True and res["weak_model"] is True
    assert res["mae_improvement_vs_baseline"] < 0.10


def test_skewed_unstable_uses_relative_mae_spread():
    def r(name, mae, std):
        row = mae_row(name, mae, mae)
        row["metrics"]["mae"]["std"] = std
        row["metrics"]["r2"]["std"] = 0.5  # a wide R2 spread alone must not make it unstable
        return row

    board = [r("baseline", 100.0, 5.0), r("linear", 40.0, 12.1), r("random_forest", 40.0, 11.9)]
    _diagnose(board, "r2", skewed=True)
    by = {x["model"]: x for x in board}
    assert by["linear"]["unstable"] is True and by["random_forest"]["unstable"] is False


def test_class_weighting_leaves_the_baseline_alone():
    X = pd.DataFrame({"a": np.arange(100.0)})
    plain, weighted = _candidates("classification", X), _candidates("classification", X, imbalanced=True)
    assert plain["baseline"].named_steps["model"].get_params() == weighted["baseline"].named_steps["model"].get_params()
    assert weighted["baseline"].named_steps["model"].strategy == "most_frequent"


def test_weighted_boosting_is_capped_and_predicts_probabilities():
    rng = np.random.default_rng(0)
    n = 3000
    X = pd.DataFrame({"a": rng.normal(size=n)})
    y = pd.Series(np.where(X["a"] > 1.5, "late", "ok"))
    pipe = _candidates("classification", X, imbalanced=True)["gradient_boosting"]
    capper = pipe.named_steps["model"]
    capper.set_params(max_rows=500)
    pipe.fit(X, y)
    assert capper.estimator_.n_features_in_ == 1 and list(pipe.classes_) == ["late", "ok"]
    assert pipe.predict_proba(X.iloc[:4]).shape == (4, 2)
    assert (pipe.predict(X) == y).mean() > 0.9
