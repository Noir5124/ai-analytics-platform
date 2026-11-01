from evaluation.summary import gain, summarise


def test_gain_regression_uses_r2_difference():
    assert gain("regression", False, 0.6, 0.0, 1, 2) == 0.6


def test_gain_skewed_uses_mae_ratio():
    assert gain("regression", True, 0.1, 0.0, 5.0, 10.0) == 0.5


def test_gain_classification_uses_f1_difference():
    assert round(gain("classification", False, 0.7, 0.45, 0, 0), 2) == 0.25


def test_gain_handles_zero_baseline_mae():
    assert gain("regression", True, 0.1, 0.0, 0.0, 0.0) == 0.0
    assert gain("regression", True, 0.1, 0.0, 1.0, 0.0) == 0.0


def _payload():
    row = lambda m, mean, mae, tied=False: {"model": m, "tied": tied, "metrics": {"r2": {"mean": mean, "std": 0.02}, "mae": {"mean": mae, "std": 0.1}}}  # noqa: E731
    return {
        "task": "regression", "primary_metric": "r2", "skewed_target": False, "rows_used": 400,
        "leaderboard": [row("random_forest", 0.7, 2.0, True), row("linear", 0.69, 2.1, True), row("baseline", 0.0, 4.0)],
        "best_model": "linear", "best_scoring_model": "random_forest", "tied_with": ["random_forest"],
        "baseline_model": "baseline", "weak_model": False, "suspiciously_good": False,
        "validation": {"kind": "kfold"}, "feature_schema": {"inputs": [{"name": "a"}, {"name": "b"}]},
        "interval": {"holdout_coverage": 0.9, "holdout_avg_width": 3.0, "q": 1.5},
        "excluded_features": [{"column": "c", "reason": "identifier"}],
        "importance": [{"feature": "a", "share": 0.6}], "mae_improvement_vs_baseline": 0.475,
    }


def test_summarise_maps_payload_to_record_fields():
    r = summarise(_payload(), 12.3456)
    assert r["score_mean"] == 0.69 and r["score_std"] == 0.02 and r["baseline_mean"] == 0.0
    assert r["gain"] == 0.69 and r["n_inputs"] == 2 and r["validation_kind"] == "kfold"
    assert r["models"]["random_forest"] == {"mean": 0.7, "std": 0.02, "tied": True}
    assert r["interval"] == {"holdout_coverage": 0.9, "avg_width": 3.0}
    assert r["seconds"] == 12.35 and r["mae_gain"] == 0.475 and r["tied_with"] == ["random_forest"]
