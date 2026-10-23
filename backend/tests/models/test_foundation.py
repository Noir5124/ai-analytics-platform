"""TabICL candidate, CPU-only: skip reasons without a GPU, and the adapter contract against a fake estimator (the real
model runs only in the GPU image)."""
import json
import math

import numpy as np
import pandas as pd
import pytest
from sklearn.linear_model import LogisticRegression, Ridge

from app.models import foundation
from app.models.ties import SIMPLICITY
from app.models.train import train_and_select
from tests.models.test_train import frame


def _gpu(monkeypatch, supports=True):
    monkeypatch.setattr(foundation, "engine_info", lambda: {"gpu": True, "device": "Fake GPU"})
    monkeypatch.setattr(foundation, "_supports", lambda task: supports)


class FakeClassifier:
    """What the adapter hands to TabICL's classifier: records the array it was given."""
    seen: list = []
    fits = 0
    oom_from_fit = None  # raise a CUDA out-of-memory error on every fit from this count on

    def __init__(self, **params):
        self.params = params
        self.inner = LogisticRegression(max_iter=500)

    def fit(self, X, y):
        FakeClassifier.fits += 1
        FakeClassifier.seen.append(X)
        if FakeClassifier.oom_from_fit is not None and FakeClassifier.fits >= FakeClassifier.oom_from_fit:
            raise RuntimeError("CUDA out of memory. Tried to allocate 2.00 GiB")
        self.inner.fit(X, y)
        self.classes_ = self.inner.classes_
        return self

    def predict_proba(self, X):
        return self.inner.predict_proba(X)


class FakeRegressor:
    def __init__(self, **params):
        self.inner = Ridge()

    def fit(self, X, y):
        self.inner.fit(X, y)
        return self

    def predict(self, X):
        return self.inner.predict(X)


@pytest.fixture(autouse=True)
def _reset_fake():
    FakeClassifier.seen, FakeClassifier.fits = [], 0
    FakeClassifier.oom_from_fit = None


def _install_fakes(monkeypatch):
    monkeypatch.setattr(foundation.TabICLClf, "_estimator", lambda self: FakeClassifier(**self._params()))
    monkeypatch.setattr(foundation.TabICLReg, "_estimator", lambda self: FakeRegressor(**self._params()))


def _classification(n=500):
    X, _ = frame(n)
    y = pd.Series(np.where(X["a"] + np.random.default_rng(1).normal(scale=0.5, size=n) > 0, "late", "ok"))
    return X, y


def test_without_a_gpu_the_model_is_skipped_with_a_reason_and_the_run_is_unaffected():
    assert foundation.skip_reason("classification", 100, 5) == "GPU not available"
    X, y = _classification(300)
    res, _ = train_and_select(X, y, "classification")
    assert res["engine"] == {"gpu": False, "device": None}
    assert res["skipped_models"] == [{"model": "tabicl", "reason": "GPU not available"}]
    assert "tabicl" not in {r["model"] for r in res["leaderboard"]} and "tabicl" not in res["tuned"]
    json.dumps(res, allow_nan=False)


def test_size_and_task_guards(monkeypatch):
    _gpu(monkeypatch)
    assert foundation.skip_reason("classification", 20_000, 500) is None
    assert foundation.skip_reason("regression", 20_000, 10) is None
    assert foundation.skip_reason("classification", 20_001, 10) == "Dataset too large for the GPU model"
    assert foundation.skip_reason("regression", 100, 501) == "Dataset too large for the GPU model"
    _gpu(monkeypatch, supports=False)
    assert foundation.skip_reason("regression", 100, 5) == "Not available for number predictions"


def test_adapter_preprocessing_and_sklearn_contract(monkeypatch):
    _install_fakes(monkeypatch)
    X, y = _classification(200)
    X.loc[::9, "a"] = np.nan
    X.loc[::7, "grp"] = None
    model = foundation.TabICLClf().fit(X, y)
    given = FakeClassifier.seen[0]
    assert given.dtype == np.float32 and given.shape == (200, 3) and np.isfinite(given).all()
    assert given[:, 2].min() == 0 and given[:, 2].max() == 3  # x, y, z and "(missing)" -> four codes
    assert list(model.classes_) == ["late", "ok"]
    new = X.iloc[:4].copy()
    new["grp"] = ["never-seen", None, "x", "y"]
    proba = model.predict_proba(new)
    assert proba.shape == (4, 2) and np.allclose(proba.sum(axis=1), 1)
    assert set(model.predict(new)) <= {"late", "ok"}


def test_fake_gpu_model_joins_the_leaderboard_and_is_last_in_the_tie_order(monkeypatch):
    _gpu(monkeypatch)
    _install_fakes(monkeypatch)
    X, y = _classification()
    res, pipe = train_and_select(X, y, "classification")
    row = next(r for r in res["leaderboard"] if r["model"] == "tabicl")
    assert all(math.isfinite(m["mean"]) for m in row["metrics"].values()) and row["tuned"] is False
    assert res["engine"] == {"gpu": True, "device": "Fake GPU"} and res["skipped_models"] == []
    assert res["tuning"]["tabicl"] == {"tuned": False, "rows": None, "reason": None}
    assert SIMPLICITY[-1] == "tabicl" and res["best_model"] != "tabicl"  # everything ties on this easy data
    assert "tabicl" in res["tied_with"]
    assert len(pipe.predict(X.iloc[:3])) == 3


def test_regression_candidate_when_supported(monkeypatch):
    _gpu(monkeypatch)
    _install_fakes(monkeypatch)
    X, y = frame()
    res, _ = train_and_select(X, y, "regression")
    assert "tabicl" in {r["model"] for r in res["leaderboard"]}


def test_out_of_memory_while_evaluating_skips_the_model_not_the_run(monkeypatch):
    _gpu(monkeypatch)
    _install_fakes(monkeypatch)
    FakeClassifier.oom_from_fit = 1
    X, y = _classification()
    res, _ = train_and_select(X, y, "classification")
    assert "tabicl" not in {r["model"] for r in res["leaderboard"]} and "tabicl" not in res["tuned"]
    assert res["skipped_models"] == [{"model": "tabicl", "reason": "GPU ran out of memory"}]
    assert res["best_model"] != "tabicl"


def test_out_of_memory_on_the_holdout_fit_of_the_recommended_model_falls_back_to_the_next_one(monkeypatch):
    import app.models.train as train
    _gpu(monkeypatch)
    _install_fakes(monkeypatch)
    real = train.apply_tie_rule

    def prefer_tabicl(rows, primary, skewed, baseline):  # force the GPU model to be the recommendation
        best, others = real(rows, primary, skewed, baseline)
        gpu = next((r for r in rows if r["model"] == "tabicl"), None)
        return (gpu, others) if gpu else (best, others)

    monkeypatch.setattr(train, "apply_tie_rule", prefer_tabicl)
    FakeClassifier.oom_from_fit = 6  # five CV folds pass; the holdout fit of the recommended model runs out of memory
    X, y = _classification()
    res, _ = train_and_select(X, y, "classification")
    assert res["skipped_models"] == [{"model": "tabicl", "reason": "GPU ran out of memory"}]
    assert res["best_model"] != "tabicl" and "tabicl" not in {r["model"] for r in res["leaderboard"]}
    json.dumps(res, allow_nan=False)
