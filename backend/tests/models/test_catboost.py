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
    info = res["tuning"]["catboost"]  # tuned, or (only on a very slow machine) a disclosed reason it was skipped
    assert info["tuned"] is (info["reason"] is None) and (info["tuned"] is False or info["rows"] >= 300)
    assert res["tuned"]["linear"] is False and res["tuning"]["linear"] == {"tuned": False, "rows": None, "reason": None}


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


def test_early_stopping_part_follows_the_validation_kind():
    rng = np.random.default_rng(0)
    X = pd.DataFrame({"a": rng.normal(size=400)}, index=np.arange(400))
    ev_time = CatBoostReg(split="time")._eval_split(X, None)
    assert ev_time[0].max() < ev_time[1].min() and len(ev_time[1]) == 40
    groups = np.repeat(np.arange(40), 10)
    tr, ev = CatBoostReg(split="group", groups=groups)._eval_split(X, None)
    assert not set(groups[tr]) & set(groups[ev]) and len(ev) > 0
    tr, ev = CatBoostReg()._eval_split(X, None)
    assert len(ev) == 40 and not set(tr) & set(ev)
    # a fold keeps the original index labels: groups are looked up by label, not position
    fold = X.iloc[100:300]
    tr, ev = CatBoostReg(split="group", groups=groups)._eval_split(fold, None)
    assert not set(groups[fold.index.to_numpy()[tr]]) & set(groups[fold.index.to_numpy()[ev]])


def test_catboost_fits_with_time_and_group_split():
    X, y = frame(300)
    groups = np.repeat(np.arange(30), 10)
    assert np.isfinite(CatBoostReg(iterations=30, split="time").fit(X, y).predict(X.iloc[:3])).all()
    assert np.isfinite(CatBoostReg(iterations=30, split="group", groups=groups).fit(X, y).predict(X.iloc[:3])).all()


@pytest.mark.filterwarnings("ignore:y_pred contains classes not in y_true")  # early folds never see the rare class
def test_time_validation_with_a_class_that_first_appears_late_does_not_crash():
    # The rare class first shows up in the last 10% of the first expanding-window training part, so CatBoost's own
    # early-stopping split (latest 10% of each training part) used to leave it out of the fit part and raise.
    from app.models.validation import Validation
    n = 1200
    rng = np.random.default_rng(0)
    X = pd.DataFrame({"a": rng.normal(size=n), "b": rng.normal(size=n)})
    y = pd.Series(np.where(X["a"] > 0, "yes", "no"), dtype=object)
    y.iloc[190:200] = "rare"
    y.iloc[600:610] = "rare"
    validation = Validation("time", "classification", "when", "r", np.arange(n))
    res, pipe = train_and_select(X, y, "classification", validation)
    assert any(r["model"] == "catboost" for r in res["leaderboard"]) or any(
        s["model"] == "catboost" for s in res["skipped_models"])
    cb = next(r for r in res["leaderboard"] if r["model"] == "catboost")
    assert np.isfinite(cb["metrics"][res["primary_metric"]]["mean"])


def test_catboost_classifier_keeps_all_classes_when_the_eval_part_has_an_unseen_class():
    n = 300
    rng = np.random.default_rng(1)
    X = pd.DataFrame({"a": rng.normal(size=n)})
    y = np.where(X["a"] > 0, "yes", "no").astype(object)
    y[-5:] = "rare"  # only in the latest rows
    model = CatBoostClf(iterations=20, split="time").fit(X, y)
    assert list(model.classes_) == ["no", "rare", "yes"]
    assert model.predict_proba(X.iloc[:4]).shape == (4, 3)


def test_catboost_fits_without_an_eval_set_when_no_split_is_usable(monkeypatch):
    # force the last-resort branch: no early-stopping part, fixed number of iterations
    monkeypatch.setattr(CatBoostClf, "_classifier_split_ok", lambda self, y, tr, ev: False)
    n = 200
    rng = np.random.default_rng(3)
    X = pd.DataFrame({"a": rng.normal(size=n)})
    y = np.where(X["a"] > 0, "yes", "no").astype(object)
    model = CatBoostClf(iterations=25, split="time").fit(X, y)
    assert model.model_.tree_count_ == 25  # no early stopping, no best-iteration trimming
    assert "od_type" not in model.model_.get_params()
    proba = model.predict_proba(X.iloc[:5])
    assert proba.shape == (5, 2) and np.allclose(proba.sum(axis=1), 1)
    assert (model.predict(X) == y).mean() > 0.9
