"""Insight accuracy: does what the app claims match data whose truth we know? (seeded generators in ground_truth_data)

Run alone with `pytest tests/models/test_ground_truth.py -m ground_truth`. A test that exposes a real weakness is kept
with its correct assertion and marked xfail with the reason; none is weakened to pass."""
import math
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from app.kpis.engine import compute_kpis
from app.kpis.timeaxis import resolve_time_axis
from app.models import conformal, tuning
from app.models.forecast import forecast_series
from app.models.prediction_stage import prediction_stage
from app.pipeline.analytics.segments import segments_stage
from app.simulate import counterfactual, model_whatif
from tests.models import ground_truth_data as gt
from tests.models.helpers import prepared

pytestmark = pytest.mark.ground_truth


@pytest.fixture(scope="module", autouse=True)
def fast_models():
    """The settings search is slow and not what is being checked here (the suite's conftest only patches per test)."""
    patch = pytest.MonkeyPatch()
    patch.setattr(tuning, "TUNE_MAX_ROWS", 0)
    yield
    patch.undo()


class Fitted:
    def __init__(self, make, niches=("other",), **kw):
        self.df, self.truth = make(**kw)
        cleaned, ctx = prepared(self.df, list(niches), self.truth["target"])
        stage = prediction_stage(cleaned, ctx)
        self.payload, self.ctx = stage.payload, ctx
        import io

        import joblib

        self.pipeline = joblib.load(io.BytesIO(stage.artifacts["model"]))  # bytes produced a moment ago by the stage

    @property
    def shares(self) -> dict[str, float]:
        return {i["feature"]: i["share"] for i in self.payload["importance"]}

    @property
    def excluded(self) -> dict[str, str]:
        return {e["column"]: e["reason"] for e in self.payload["excluded_features"]}

    def entry(self):
        record = SimpleNamespace(metrics=self.payload["model_record"]["metrics"], feature_schema=self.payload["feature_schema"])
        return model_whatif.load_entry(self.pipeline, record)

    def schema(self, name: str) -> dict:
        return next(i for i in self.payload["feature_schema"]["inputs"] if i["name"] == name)


@pytest.fixture(scope="module")
def linear():
    return Fitted(gt.make_linear)


@pytest.fixture(scope="module")
def threshold():
    return Fitted(gt.make_threshold)


@pytest.fixture(scope="module")
def noise():
    return Fitted(gt.make_noise_target)


@pytest.fixture(scope="module")
def leaky():
    return Fitted(gt.make_leaky)


@pytest.fixture(scope="module")
def classification():
    return Fitted(gt.make_classification)


def test_linear_drivers_are_recovered(linear):
    ranked = list(linear.shares)
    assert set(ranked[:2]) == {"a", "b"}
    assert linear.shares["a"] + linear.shares["b"] >= 0.85
    assert all(linear.shares.get(n, 0.0) < 0.05 for n in linear.truth["noise"])


def test_whatif_direction_matches_truth(linear):
    entry = linear.entry()
    base = entry.baseline_output["value"]
    effects = {}
    for name in ("a", "b", "n1"):
        high = model_whatif.simulate(entry, {name: linear.schema(name)["p95"]})[0]["value"]
        effects[name] = high - base
    assert effects["a"] > 0 and effects["b"] > 0
    assert abs(effects["n1"]) < 0.05 * effects["a"]


@pytest.mark.xfail(strict=False, reason="counterfactual search offers a second suggestion that pairs a real driver with a "
                   "noise column (n4): any extra driver set is shown if it reaches the goal, whether or not it matters")
def test_counterfactual_changes_a_true_driver_not_noise(linear):
    entry = linear.entry()
    drivers = model_whatif.build_config(linear.payload)["drivers"]
    goal = counterfactual.parse_goal(entry, {"change_pct": 20})
    found = counterfactual.suggest(entry, drivers, {}, goal)
    assert found["found"] and found["suggestions"]
    changed = {c["driver"] for s in found["suggestions"] for c in s["changes"]}
    assert changed and changed <= {"a", "b"}


def test_threshold_driver_found_and_noise_not_claimed(threshold):
    assert "c" in list(threshold.shares)[:2]
    assert all(threshold.shares.get(n, 0.0) < 0.10 for n in threshold.truth["noise"])


@pytest.mark.xfail(strict=False, reason="on a pure-noise target the model is flagged weak but the driver chart still names one "
                   "random column as 100% of the importance (stability filtering is the planned fix)")
def test_pure_noise_target_makes_no_claims(noise):
    p = noise.payload
    assert p["weak_model"] is True and p["suspiciously_good"] is False
    shares = noise.shares
    assert not shares or max(shares.values()) < 0.5


def test_leak_copy_and_product_are_excluded_or_flagged(leaky):
    assert "copy_of_y" in leaky.excluded
    for factor in leaky.truth["product_factors"]:
        assert "calculated as" in leaky.excluded.get(factor, ""), leaky.excluded


def test_classification_driver_and_imbalance_handled(classification):
    p = classification.payload
    assert "tenure" in list(classification.shares)[:2]
    best = next(r for r in p["leaderboard"] if r["model"] == p["best_model"])
    base = next(r for r in p["leaderboard"] if r["model"] == p["baseline_model"])
    assert best["metrics"]["f1_macro"]["mean"] - base["metrics"]["f1_macro"]["mean"] > 0.05
    assert p["imbalanced"] is True
    assert 0.8 <= p["prediction_set"]["holdout_coverage"] <= 0.97


def test_conformal_range_covers_about_ninety_percent_on_fresh_draw(linear):
    fresh, _ = gt.make_linear(seed=99)
    inputs = [i["name"] for i in linear.payload["feature_schema"]["inputs"]]
    params = linear.payload["model_record"]["metrics"]["conformal"]
    assert params is not None
    pred = linear.pipeline.predict(fresh[inputs])
    coverage = conformal.holdout_regression(params, fresh["y"].to_numpy(), pred)["holdout_coverage"]
    assert 0.85 <= coverage <= 0.95, coverage


# ---------------------------------------------------------------- KPIs and analytics on known sales

SALES = ["sales_retail"]
KPI_ROUNDING = 5e-6  # the app rounds each KPI value to 6 significant digits


@pytest.fixture(scope="module")
def sales():
    df, truth = gt.make_sales()
    cleaned, ctx = prepared(df, SALES, "revenue")
    kpis = {k["id"]: k for k in compute_kpis(cleaned, ctx.columns, SALES, resolve_time_axis(cleaned, ctx.columns))}
    return SimpleNamespace(df=df, truth=truth, cleaned=cleaned, ctx=ctx, kpis=kpis)


def test_kpi_values_match_known_truth(sales):
    k, t = sales.kpis, sales.truth
    assert k["total_revenue"]["status"] == "ok"
    assert math.isclose(k["total_revenue"]["value"], t["total_revenue"], rel_tol=KPI_ROUNDING)
    assert math.isclose(k["avg_order_value"]["value"], t["avg_order_value"], rel_tol=KPI_ROUNDING)
    assert math.isclose(k["units_sold"]["value"], t["units"], rel_tol=KPI_ROUNDING)
    by_category = {i["label"]: i["value"] for i in k["total_revenue"]["group"]["items"]}
    expected = sales.df.groupby("product_category")["revenue"].sum().to_dict()
    assert set(by_category) == set(expected)
    for label, value in expected.items():
        assert math.isclose(by_category[label], value, rel_tol=KPI_ROUNDING)


def test_kpi_trend_and_top_segment_match_truth(sales):
    rev = sales.kpis["total_revenue"]
    assert rev["delta"] > 0
    assert rev["delta_periods"] == [sales.truth["previous_month"], sales.truth["last_month"]]
    assert math.isclose(rev["delta_pct"], sales.truth["monthly_growth"] * 100, rel_tol=0.02)
    chart = next(c for c in segments_stage(sales.cleaned, sales.ctx).payload["charts"] if "region" in c["id"])
    top = max(chart["data"], key=lambda row: row["value"])
    assert top["label"] == sales.truth["top_region"]


def test_kpi_unavailable_when_role_missing(sales):
    df = sales.df.drop(columns=["quantity"])
    cleaned, ctx = prepared(df, SALES, "revenue")
    kpis = {k["id"]: k for k in compute_kpis(cleaned, ctx.columns, SALES, resolve_time_axis(cleaned, ctx.columns))}
    assert kpis["units_sold"]["status"] == "unavailable" and "quantity" in kpis["units_sold"]["reason"]
    assert "value" not in kpis["units_sold"]
    assert kpis["total_revenue"]["status"] == "ok"


@pytest.mark.xfail(strict=False, reason="model choice rests on a 3-period holdout: plain ETS (MAE 4.3) beat the seasonal "
                   "models (5.1) on a series with a clear yearly cycle, so the forecast is labelled non-seasonal")
def test_forecast_picks_seasonal_model_on_seasonal_series():
    periods, truth = gt.make_seasonal_series()
    result = forecast_series(periods, truth["granularity"], 3, False)
    assert result["seasonal"] is True
    assert result["model_selected"].startswith("seasonal_"), result["candidates"]
