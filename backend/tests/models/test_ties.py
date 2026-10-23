import numpy as np
import pandas as pd

from app.models.ties import apply_tie_rule
from app.models.train import train_and_select


def row(name, mean, std=0.02, mae=None):
    metrics = {"r2": {"mean": mean, "std": std}, "f1_macro": {"mean": mean, "std": std}}
    if mae is not None:
        metrics["mae"] = {"mean": mae, "std": 0.1}
    return {"model": name, "metrics": metrics}


def test_three_way_tie_recommends_linear():
    rows = [row("gradient_boosting", 0.85), row("random_forest", 0.85), row("linear", 0.85), row("baseline", 0.3)]
    best, others = apply_tie_rule(rows, "f1_macro", False, "baseline")
    assert best["model"] == "linear" and sorted(others) == ["gradient_boosting", "random_forest"]
    assert [r["tied"] for r in rows] == [True, True, True, False]


def test_within_best_std_or_one_point_is_tied_beyond_is_not():
    rows = [row("catboost", 0.80, std=0.05), row("random_forest", 0.76), row("linear", 0.74), row("baseline", 0.1)]
    best, others = apply_tie_rule(rows, "r2", False, "baseline")  # floor = 0.80 - 0.05 = 0.75
    assert best["model"] == "random_forest" and others == ["catboost"]
    assert [r["tied"] for r in rows] == [True, True, False, False]


def test_single_winner_is_not_marked_tied_and_simplest_order_is_respected():
    rows = [row("catboost", 0.9, std=0.0), row("linear", 0.7), row("baseline", 0.1)]
    best, others = apply_tie_rule(rows, "r2", False, "baseline")
    assert best["model"] == "catboost" and others == [] and not any(r["tied"] for r in rows)
    rows = [row("catboost", 0.85), row("gradient_boosting", 0.85), row("baseline", 0.1)]
    assert apply_tie_rule(rows, "r2", False, "baseline")[0]["model"] == "gradient_boosting"


def test_skewed_targets_tie_on_three_percent_mae():
    rows = [row("random_forest", 0.3, mae=100.0), row("gradient_boosting", 0.2, mae=102.9),
            row("linear", 0.1, mae=103.5), row("baseline", 0.0, mae=200.0)]
    best, others = apply_tie_rule(rows, "r2", True, "baseline")
    assert best["model"] == "random_forest" and others == ["gradient_boosting"]
    assert rows[2]["tied"] is False


def test_end_to_end_linear_signal_with_heavy_noise_recommends_linear():
    rng = np.random.default_rng(3)
    X = pd.DataFrame({"a": rng.normal(size=500), "b": rng.normal(size=500)})
    y = pd.Series(X["a"] + 0.5 * X["b"] + rng.normal(scale=2.0, size=500))
    res, _ = train_and_select(X, y, "regression")
    tied = [r["model"] for r in res["leaderboard"] if r["tied"]]
    assert res["best_model"] == "linear" and set(tied) == {"linear", *res["tied_with"]}
