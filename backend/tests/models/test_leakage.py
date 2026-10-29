import time

import numpy as np
import pandas as pd

from app.models.leakage import derived_exclusions, formula_exclusions, leakage_exclusions


def test_leaky_feature_excluded():
    rng = np.random.default_rng(0)
    X = pd.DataFrame({"x": rng.normal(size=500), "noise": rng.normal(size=500)})
    out = leakage_exclusions(X, X["x"] * 3.0, "regression")  # target = a*x exactly
    assert [e["column"] for e in out] == ["x"] and out[0]["reason"] == "possible leakage" and out[0]["score"] >= 0.98


def test_nonlinear_leak_caught_by_single_feature_cv():
    rng = np.random.default_rng(1)
    X = pd.DataFrame({"x": rng.uniform(-3, 3, 800), "noise": rng.normal(size=800)})
    assert [e["column"] for e in leakage_exclusions(X, X["x"] ** 2, "regression")] == ["x"]


def test_categorical_perfect_predictor_of_class_flagged():
    rng = np.random.default_rng(2)
    cat = rng.choice(["a", "b", "c"], 600)
    X = pd.DataFrame({"cat": cat, "noise": rng.normal(size=600)})
    out = leakage_exclusions(X, pd.Series(np.where(cat == "a", "yes", "no")), "classification")
    assert [e["column"] for e in out] == ["cat"]


def test_imbalanced_target_alone_does_not_flag_features():
    rng = np.random.default_rng(3)
    X = pd.DataFrame({"noise": rng.normal(size=1000)})
    y = pd.Series(np.where(rng.random(1000) < 0.99, "no", "yes"))
    assert leakage_exclusions(X, y, "classification") == []


def test_honest_features_kept():
    rng = np.random.default_rng(4)
    X = pd.DataFrame({"a": rng.normal(size=500), "b": rng.normal(size=500)})
    assert leakage_exclusions(X, X["a"] + rng.normal(scale=1.0, size=500), "regression") == []


def test_perfectly_leaked_feature_flagged_even_with_99_5_percent_majority():
    rng = np.random.default_rng(6)
    leak = rng.random(4000) < 0.005
    X = pd.DataFrame({"leak": leak.astype(float), "noise": rng.normal(size=4000)})
    out = leakage_exclusions(X, pd.Series(np.where(leak, "yes", "no")), "classification")
    assert [e["column"] for e in out] == ["leak"]


def test_derivation_rules_by_role():
    columns = {"revenue": {"role": "revenue"}, "unit_price": {"role": "price"}, "qty": {"role": "quantity"},
               "region": {"role": "region"}, "cost": {"role": "cost"}}
    out = derived_exclusions(columns, "revenue", ["unit_price", "qty", "region", "cost", "new_col"])
    assert out == [{"column": "unit_price", "reason": "derived from the target"},
                   {"column": "qty", "reason": "derived from the target"}]
    assert derived_exclusions({"flag": {"role": "return_flag"}, "x": {"role": "price"}}, "flag", ["x"]) == []


def test_late_flag_target_excludes_status_column():
    columns = {"late": {"role": "late_flag"}, "order_status": {"role": "status"}, "carrier": {"role": "carrier"},
               "days": {"role": "delivery_time"}}
    out = derived_exclusions(columns, "late", ["order_status", "carrier", "days"])
    assert [e["column"] for e in out] == ["order_status", "days"]


def test_status_target_excludes_late_and_timing_columns():
    columns = {"order_status": {"role": "status"}, "late": {"role": "late_flag"}, "days": {"role": "delivery_time"},
               "promised": {"role": "promised_time"}, "lag": {"role": "delay"}, "carrier": {"role": "carrier"}}
    out = derived_exclusions(columns, "order_status", ["late", "days", "promised", "lag", "carrier"])
    assert [e["column"] for e in out] == ["late", "days", "promised", "lag"]


def _shipping(n=800, seed=0):
    rng = np.random.default_rng(seed)
    return pd.DataFrame({
        "shipping_cost": rng.uniform(50, 900, n),
        "distance_km": rng.uniform(5, 500, n),
        "weight": rng.uniform(1, 40, n),
        "noise": rng.normal(size=n),
    })


def test_ratio_target_drops_the_numerator_and_keeps_the_denominator():
    X = _shipping()
    y = X["shipping_cost"] / X["distance_km"] * (1 + np.random.default_rng(1).normal(scale=0.005, size=len(X)))
    out = formula_exclusions(X, y, "regression", "cost_per_km")
    assert [e["column"] for e in out] == ["shipping_cost"]
    assert out[0]["reason"] == "cost_per_km looks calculated as shipping_cost ÷ distance_km" and out[0]["score"] >= 0.98


def test_product_target_drops_both_factors():
    rng = np.random.default_rng(2)
    X = pd.DataFrame({"price": rng.uniform(5, 100, 800), "qty": rng.integers(1, 20, 800).astype(float),
                      "noise": rng.normal(size=800)})
    y = X["price"] * X["qty"] * (1 + rng.normal(scale=0.005, size=800))
    out = formula_exclusions(X, y, "regression", "order_total")
    assert [e["column"] for e in out] == ["price", "qty"]
    assert all(e["reason"] == "order_total looks calculated as price × qty" for e in out)


def test_unrelated_or_non_regression_target_drops_nothing():
    X = _shipping()
    y = pd.Series(np.random.default_rng(3).normal(size=len(X)) + 5)
    assert formula_exclusions(X, y, "regression", "t") == []
    assert formula_exclusions(X, pd.Series(np.where(y > 5, "a", "b")), "classification", "t") == []
    honest = X["shipping_cost"] + X["distance_km"] * 2 + np.random.default_rng(4).normal(scale=200, size=len(X))
    assert formula_exclusions(X, honest, "regression", "t") == []


def test_ratio_check_skips_zero_denominators_and_missing_values():
    X = _shipping()
    X.loc[::7, "distance_km"] = 0.0
    X.loc[::11, "shipping_cost"] = np.nan
    y = X["shipping_cost"] / X["distance_km"].replace(0, np.nan)
    out = formula_exclusions(X, y, "regression", "ratio")
    assert [e["column"] for e in out] == ["shipping_cost"]


def test_formula_check_is_deterministic_and_fast_on_20k_by_25():
    rng = np.random.default_rng(5)
    X = pd.DataFrame({f"c{i}": rng.uniform(1, 100, 20_000) for i in range(25)})
    y = X["c3"] * X["c9"] * (1 + rng.normal(scale=0.003, size=20_000))
    started = time.perf_counter()
    first = formula_exclusions(X, y, "regression", "t")
    elapsed = time.perf_counter() - started
    assert [e["column"] for e in first] == ["c3", "c9"] and first == formula_exclusions(X, y, "regression", "t")
    assert elapsed < 1.0
