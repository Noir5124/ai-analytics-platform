import time

import numpy as np
import pytest
import pandas as pd
from sklearn.model_selection import KFold, cross_validate

from app.models import tuning
from app.models.train import _candidates, _evaluate, _with_tuning
from app.models.tuning import HGB_SPACE, tune, tuned
from app.models.validation import Validation, shuffled_validation

pytestmark = pytest.mark.tuned


def data(n=800, seed=0):
    rng = np.random.default_rng(seed)
    X = pd.DataFrame({"a": rng.normal(size=n), "b": rng.normal(size=n), "g": rng.choice(["x", "y"], n)})
    return X, pd.Series(X["a"] * 2 + rng.normal(size=n))


def wrapped(X):
    plain = _candidates("regression", X)
    return _with_tuning(plain, "regression", shuffled_validation("regression"), "r2")


def test_tune_returns_params_from_the_space():
    X, y = data()
    w = wrapped(X)["gradient_boosting"]
    params, info = tune(w.estimator, X, y, "regression", "kfold", w.space, "r2")
    assert info["tuned"] is True and set(params) == set(w.space)
    assert all(params[k] in w.space[k] for k in params)


def test_search_inside_each_fold_never_sees_evaluation_rows(monkeypatch):
    X, y = data()
    seen = []

    class Spy(tuning.HalvingRandomSearchCV):
        def fit(self, Xf, yf=None, **kw):
            seen.append(set(Xf.index))
            return super().fit(Xf, yf, **kw)

    monkeypatch.setattr(tuning, "HalvingRandomSearchCV", Spy)
    splits = list(KFold(4, shuffle=True, random_state=0).split(X))
    cross_validate(wrapped(X)["gradient_boosting"], X, y, cv=splits, scoring="r2", n_jobs=1, error_score="raise")
    assert len(seen) == 4
    for fitted, (train, test) in zip(seen, splits):
        assert fitted <= set(train) and not fitted & set(test)


def test_wrapper_fits_a_usable_pipeline_and_records_the_choice():
    X, y = data()
    est = wrapped(X)["gradient_boosting"].fit(X, y)
    assert est.tune_info_["tuned"] is True and est.best_params_
    assert est.predict(X.iloc[:5]).shape == (5,) and hasattr(est.estimator_, "named_steps")


def test_skip_reasons_for_large_runs_and_slow_runs():
    now = time.monotonic()
    assert tuning.skip_reason(20_000, now) is None
    assert "Skipped above" in tuning.skip_reason(20_001, now)
    assert "taking long" in tuning.skip_reason(1_000, now - 61)


def test_skipped_model_is_evaluated_as_its_plain_pipeline(monkeypatch):
    X, y = data(300)
    monkeypatch.setattr(tuning, "TUNE_MAX_ROWS", 100)
    candidates = wrapped(X)
    splits = list(KFold(3, shuffle=True, random_state=0).split(X))
    rows = _evaluate({"gradient_boosting": candidates["gradient_boosting"]}, X, y, splits,
                     {"r2": "r2", "mae": "neg_mean_absolute_error"}, "r2", "regression", time.monotonic())
    assert rows[0]["tuned"] is False and "Skipped above" in rows[0]["tuning_note"]


def test_search_sample_is_a_deterministic_function_of_width():
    assert tuning.search_rows("gradient_boosting", 3) == tuning.TUNE_ROWS
    assert tuning.search_rows("gradient_boosting", 60) == 1000
    assert tuning.search_rows("catboost", 60) == 500
    assert tuning.search_rows("catboost", 10_000) == tuning.MIN_TUNE_ROWS
    X, _ = data(300)
    plain = _candidates("regression", X)
    wide = _with_tuning(plain, "regression", shuffled_validation("regression"), "r2", 60)
    assert wide["gradient_boosting"].search_rows == 1000 and wide["catboost"].search_rows == 500


def test_search_rows_cap_the_sample(monkeypatch):
    X, y = data(800)
    seen = []

    class Spy(tuning.HalvingRandomSearchCV):
        def fit(self, Xf, yf=None, **kw):
            seen.append(len(Xf))
            return super().fit(Xf, yf, **kw)

    monkeypatch.setattr(tuning, "HalvingRandomSearchCV", Spy)
    wrapped(X)["gradient_boosting"].set_params(search_rows=500).fit(X, y)
    assert seen == [500]


def _spy_folds(monkeypatch, kind, splits, X, y, groups=None):
    seen = []

    class Spy(tuning.HalvingRandomSearchCV):
        def fit(self, Xf, yf=None, **kw):
            seen.append(set(Xf.index))
            return super().fit(Xf, yf, **kw)

    monkeypatch.setattr(tuning, "HalvingRandomSearchCV", Spy)
    plain = _candidates("regression", X)
    est = _with_tuning(plain, "regression", Validation(kind, "regression", None, "", groups), "r2")["gradient_boosting"]
    cross_validate(est, X, y, cv=splits, scoring="r2", n_jobs=1, error_score="raise")
    assert len(seen) == len(splits)
    for fitted, (train, test) in zip(seen, splits):
        assert fitted <= set(train) and not fitted & set(test)


def test_search_never_sees_evaluation_rows_under_time_validation(monkeypatch):
    X, y = data(600)
    splits = Validation("time", "regression", None, "", None).splits(X, y)
    _spy_folds(monkeypatch, "time", splits, X, y)


def test_search_never_sees_evaluation_rows_under_group_validation(monkeypatch):
    X, y = data(600)
    groups = np.repeat(np.arange(60), 10)
    splits = Validation("group", "regression", None, "", groups).splits(X, y)
    _spy_folds(monkeypatch, "group", splits, X, y, groups)
    for _, test in splits[:1]:
        assert groups[test].size


def test_fixed_settings_skip_the_search(monkeypatch):
    X, y = data(300)

    def boom(*a, **k):
        raise AssertionError("searched")

    monkeypatch.setattr(tuning, "tune", boom)
    w = wrapped(X)["gradient_boosting"]
    w.set_params(fixed={k: v[0] for k, v in w.space.items()}).fit(X, y)
    assert w.estimator_.named_steps["model"].learning_rate == 0.03


def test_search_failure_falls_back_to_defaults(monkeypatch):
    X, y = data(300)

    def boom(self, *a, **k):
        raise ValueError("no")

    monkeypatch.setattr(tuning.HalvingRandomSearchCV, "fit", boom)
    est = wrapped(X)["gradient_boosting"].fit(X, y)
    assert est.tune_info_["tuned"] is False and est.best_params_ is None
    assert est.predict(X.iloc[:2]).shape == (2,)


def test_time_and_group_kinds_tune_inside_the_fold():
    X, y = data(600)
    w = wrapped(X)["gradient_boosting"]
    assert tune(w.estimator, X, y, "regression", "time", w.space, "r2")[1]["tuned"] is True
    groups = np.repeat(np.arange(60), 10)
    assert tune(w.estimator, X, y, "regression", "group", w.space, "r2", groups)[1]["tuned"] is True


def test_tuned_helper_picks_the_right_wrapper_type():
    X, _ = data(300)
    clf = tuned(_candidates("classification", X)["gradient_boosting"], HGB_SPACE, "classification", "kfold", "f1_macro")
    reg = tuned(_candidates("regression", X)["linear"], {}, "regression", "kfold", "r2")
    assert hasattr(clf, "predict_proba") and not hasattr(reg, "predict_proba")
