import numpy as np
import pandas as pd

from app.models.leakage import derived_exclusions, leakage_exclusions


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
