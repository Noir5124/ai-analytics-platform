import math

import numpy as np
import pandas as pd
import pytest

from app.models.catboost_model import CatBoostClf, CatBoostReg
from app.models.train import _candidates, train_and_select
from tests.models.test_train import frame


@pytest.mark.tuned
def test_catboost_in_regression_leaderboard_with_finite_metrics():
    X, y = frame()
    res, pipe = train_and_select(X, y, "regression")
    row = next(r for r in res["leaderboard"] if r["model"] == "catboost")
    assert all(math.isfinite(m["mean"]) and math.isfinite(m["std"]) for m in row["metrics"].values())
    assert set(res["tuned"]) == {"linear", "random_forest", "gradient_boosting", "catboost"}
    assert res["tuned"]["catboost"] is True and res["tuned"]["linear"] is False


def test_catboost_in_classification_leaderboard():
    X, _ = frame()
    y = pd.Series(np.where(X["a"] + np.random.default_rng(1).normal(scale=0.3, size=len(X)) > 0, "late", "ok"))
    res, _ = train_and_select(X, y, "classification")
    row = next(r for r in res["leaderboard"] if r["model"] == "catboost")
    assert row["metrics"]["f1_macro"]["mean"] > 0.8 and "roc_auc" in row["metrics"]


def test_catboost_takes_missing_values_and_unseen_categories_natively():
    X, y = frame()
    X.loc[::7, "a"] = np.nan
    X.loc[::5, "grp"] = None
    model = CatBoostReg(iterations=50).fit(X, y)
    new = X.iloc[:4].copy()
    new["grp"] = ["never-seen", None, "x", "y"]
    assert np.isfinite(model.predict(new)).all()
    assert model.categorical_ == ["grp"] and "grp" in model.columns_


def test_catboost_classifier_proba_and_classes():
    X, _ = frame()
    y = pd.Series(np.where(X["a"] > 0, "hi", "lo"))
    m = CatBoostClf(iterations=50).fit(X, y)
    p = m.predict_proba(X.iloc[:3])
    assert list(m.classes_) == ["hi", "lo"] and p.shape == (3, 2) and np.allclose(p.sum(axis=1), 1)
    assert set(m.predict(X.iloc[:20])) <= {"hi", "lo"}


def test_catboost_uses_class_weights_when_imbalanced_and_log_target_wrapper_for_skew():
    X, _ = frame(200)
    clf = _candidates("classification", X, imbalanced=True)["catboost"].named_steps["model"]
    assert clf.balanced is True
    reg = _candidates("regression", X, log_target=True)["catboost"].named_steps["model"]
    assert type(reg).__name__ == "TransformedTargetRegressor" and isinstance(reg.regressor, CatBoostReg)
