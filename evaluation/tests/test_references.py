import numpy as np
import pandas as pd
import pytest

pytest.importorskip("lightgbm")

from evaluation.references import run_references  # noqa: E402


def _linear(n=1200, seed=0):
    rng = np.random.default_rng(seed)
    X = pd.DataFrame({"a": rng.normal(size=n), "b": rng.normal(size=n), "g": rng.choice(["x", "y", "z"], n)})
    y = pd.Series(3 * X["a"] + 2 * X["b"] + rng.normal(size=n))
    cut = int(n * 0.8)
    return X.iloc[:cut], y.iloc[:cut], X.iloc[cut:].reset_index(drop=True), y.iloc[cut:].reset_index(drop=True)


def test_lightgbm_reference_beats_mean_on_linear_data():
    Xtr, ytr, Xte, yte = _linear()
    out = run_references(("lightgbm",), Xtr, ytr, Xte, yte, "regression", False)
    assert out["lightgbm"]["score"] > 0.8 and out["lightgbm"]["gain"] > 0.8
    assert out["lightgbm"]["seconds"] < 30


def test_lightgbm_classification_and_unseen_category():
    Xtr, ytr, Xte, _ = _linear()
    ytr = (ytr > 0).map({True: "yes", False: "no"})
    Xte = Xte.assign(g="never_seen")
    yte = pd.Series(["yes", "no"] * (len(Xte) // 2))
    out = run_references(("lightgbm",), Xtr, ytr, Xte, yte, "classification", False, imbalanced=True)
    assert 0 <= out["lightgbm"]["score"] <= 1 and "gain" in out["lightgbm"]


def test_autogluon_missing_is_skipped_not_error():
    Xtr, ytr, Xte, yte = _linear(300)
    out = run_references(("autogluon",), Xtr, ytr, Xte, yte, "regression", False)
    assert out["autogluon"] == {"skipped": "autogluon not installed"}


def test_unknown_reference_is_skipped():
    Xtr, ytr, Xte, yte = _linear(300)
    assert "skipped" in run_references(("nope",), Xtr, ytr, Xte, yte, "regression", False)["nope"]
