import uuid
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from app.datasets.reader import read_dataframe
from app.models.forecast import ForecastError, forecast_series, forecast_stage
from app.pipeline.clean import clean_dataframe, impute_counts
from app.pipeline.profile import profile_dataframe
from app.pipeline.stages import StageContext
from tests.models.helpers import sample

FIXTURE = Path(__file__).parents[1] / "fixtures" / "supply_chain_orders_sample.csv"


def monthly(n, seed=1, base=1000.0, trend=10.0, season=0.0, start="2023-01"):
    rng = np.random.default_rng(seed)
    idx = pd.period_range(start, periods=n, freq="M")
    vals = [base + trend * i + season * np.sin(2 * np.pi * i / 12) + rng.normal(0, 5) for i in range(n)]
    return [{"label": p.strftime("%Y-%m"), "value": float(v)} for p, v in zip(idx, vals)]


def test_forecast_needs_12_periods():
    with pytest.raises(ForecastError) as exc:
        forecast_series(monthly(11), "month", 3, False)
    assert exc.value.reason == "Needs at least 12 periods of history"
    assert forecast_series(monthly(12), "month", 3, False)["forecast"]


def test_seasonal_only_with_two_seasons():
    assert forecast_series(monthly(23, season=100), "month", 3, False)["seasonal"] is False
    # the holdout fit sees n - 3 periods, so seasonal models are offered from 27 periods (two cycles before the holdout)
    for n, offered in ((24, False), (26, False), (27, True)):
        res = forecast_series(monthly(n, season=100), "month", 3, False)
        assert any(c["model"].startswith("seasonal_") for c in res["candidates"]) is offered, n
    quarters = [{"label": f"{2020 + i // 4}-Q{i % 4 + 1}", "value": 100.0 + i + 10 * (i % 4)} for i in range(12)]
    res = forecast_series(quarters, "quarter", 2, False)
    assert res["seasonal"] is True and res["forecast"][0]["label"] == "2023-Q1"


def test_labels_continue_the_history():
    res = forecast_series(monthly(14, start="2024-01"), "month", 3, False)  # ends 2025-02
    assert [f["label"] for f in res["forecast"]] == ["2025-03", "2025-04", "2025-05"]
    weeks = [{"label": str(d.date()), "value": 50.0 + i}
             for i, d in enumerate(pd.date_range("2024-01-01", periods=13, freq="W-MON"))]
    assert forecast_series(weeks, "week", 2, False)["forecast"][0]["label"] == "2024-04-01"  # the week after 2024-03-25


def test_intervals_ordered():
    for non_negative in (False, True):
        for f in forecast_series(monthly(30, season=50), "month", 6, non_negative)["forecast"]:
            assert f["lo95"] <= f["lo80"] <= f["value"] <= f["hi80"] <= f["hi95"]


def test_intervals_are_deterministic():
    assert forecast_series(monthly(20), "month", 4, False) == forecast_series(monthly(20), "month", 4, False)


def test_non_negative_clip():
    values = [300 - 25 * i for i in range(14)]
    series = [{**p, "value": float(v)} for p, v in zip(monthly(14), values)]
    clipped = forecast_series(series, "month", 6, True)["forecast"]
    assert all(f["lo95"] >= 0 and f["lo80"] >= 0 and f["value"] >= 0 for f in clipped)
    free = forecast_series(series, "month", 6, False)["forecast"]
    assert min(f["lo95"] for f in free) < 0


def test_holdout_metrics_computed():
    res = forecast_series(monthly(30), "month", 3, False)
    h = res["holdout"]
    assert h["periods"] == 3 and h["mae"] >= 0 and h["mape"] > 0
    assert res["model"] == res["model_selected"] and len(res["history"]) == 30
    assert forecast_series(monthly(12), "month", 6, False)["holdout"]["periods"] == 2  # capped at 20% of 12
    zero = [{**p, "value": 0.0 if i == 13 else p["value"]} for i, p in enumerate(monthly(14))]
    assert "mape" not in forecast_series(zero, "month", 3, False)["holdout"]  # an actual of 0


def _daily(start, end, per_day=1, seed=0):
    rng = np.random.default_rng(seed)
    dates = np.repeat(pd.date_range(start, end).to_numpy(), per_day)
    return pd.DataFrame({"order_date": dates, "revenue": rng.uniform(50, 150, len(dates)).round(2),
                         "order_id": [f"O{i}" for i in range(len(dates))]})


def _ctx(df, options=None, niches=("sales_retail",)):
    columns = profile_dataframe(df, list(niches))["columns"]
    cleaned, actions = clean_dataframe(df, columns)
    return cleaned, StageContext(columns=columns, niches=list(niches), run_id=uuid.uuid4(), raw_df=df,
                                 impute_counts=impute_counts(actions), options=options or {})


def test_partial_last_period_excluded():
    p = forecast_stage(*_ctx(_daily("2023-01-01", "2024-08-10", per_day=2))).payload  # Aug 2024 is 10 of 31 days
    assert p["partial_period_excluded"] is True
    assert p["history"][-1]["label"] == "2024-07" and p["forecast"][0]["label"] == "2024-08"
    full = forecast_stage(*_ctx(_daily("2023-01-01", "2024-08-31", per_day=2))).payload
    assert full["partial_period_excluded"] is False and full["history"][-1]["label"] == "2024-08"


def test_unavailable_paths():
    short = forecast_stage(*_ctx(_daily("2024-01-01", "2024-08-31", per_day=2))).payload
    assert short == {"status": "unavailable", "reason": "Needs at least 12 periods of history"}
    no_date = pd.DataFrame({"revenue": np.arange(200.0), "order_id": [f"O{i}" for i in range(200)]})
    assert forecast_stage(*_ctx(no_date)).payload["reason"] == "Needs a date column"
    unknown = forecast_stage(*_ctx(_daily("2023-01-01", "2024-08-31", 2), {"forecast": {"metric": "nope"}})).payload
    assert unknown == {"status": "unavailable", "reason": "Unknown metric nope"}


def test_gaps_interpolated_or_rejected():
    df = _daily("2023-01-01", "2025-02-28", per_day=2)  # 26 months
    one_gap = df[~df.order_date.between("2023-07-01", "2023-07-31")]
    p = forecast_stage(*_ctx(one_gap)).payload
    assert p["interpolated_periods"] == ["2023-07"] and len(p["history"]) == 26
    months = df.order_date.dt.to_period("M").astype(str)
    many = df[~months.isin(["2023-03", "2023-06", "2023-09", "2024-01"])]
    assert forecast_stage(*_ctx(many)).payload["reason"] == "Too many gaps in the history"


def test_stage_payload_and_chart_shape():
    p = forecast_stage(*_ctx(_daily("2023-01-01", "2024-12-31", per_day=3), {"forecast": {"horizon": 4}})).payload
    assert "status" not in p and p["horizon"] == 4 and len(p["forecast"]) == 4 and p["granularity"] == "month"
    chart = p["chart"]
    assert chart["type"] == "line" and [s["key"] for s in chart["series"]] == ["history", "forecast"]
    rows = chart["data"]
    assert len(rows) == 24 + 4
    assert rows[23]["history"] == rows[23]["forecast"]  # the lines join
    assert {"lo80", "hi80", "lo95", "hi95", "forecast"} <= set(rows[-1]) and "history" not in rows[-1]
    assert {a["type"] for a in chart["annotations"]} == {"forecast_start", "forecast_band"}


def test_default_and_explicit_metric():
    df = _daily("2023-01-01", "2024-12-31", per_day=3)
    default = forecast_stage(*_ctx(df)).payload
    assert "status" not in default and default["metric_label"]  # a pure additive KPI, or the revenue column
    col = forecast_stage(*_ctx(df, {"forecast": {"metric": "revenue"}})).payload
    assert col["metric"] == "revenue" and col["metric_label"] == "Sum of revenue" and col["unit"] == "currency"


def test_forecast_on_supply_chain_fixture():
    raw = read_dataframe(FIXTURE.read_bytes(), "csv")
    p = forecast_stage(*_ctx(raw, {"forecast": {"horizon": 3}}, niches=("supply_chain", "sales_retail"))).payload
    assert "status" not in p, p
    assert p["granularity"] == "month" and p["partial_period_excluded"] is True  # the data ends on 2025-10-01
    assert p["history"][-1]["label"] == "2025-09"
    assert [f["label"] for f in p["forecast"]] == ["2025-10", "2025-11", "2025-12"]
    assert p["seasonal"] is False and p["holdout"]["mae"] >= 0


def test_forecast_on_sales_sample():
    df, ctx = sample("sales_retail.csv", ["sales_retail"], "revenue")
    p = forecast_stage(df, ctx).payload
    assert "status" not in p and len(p["forecast"]) == 3


def test_candidates_reported_and_selected_has_lowest_holdout_mae():
    res = forecast_series(monthly(30), "month", 3, False)
    cands = res["candidates"]
    assert {c["model"] for c in cands} >= {"ets", "arima", "theta"} and all(c["holdout_mae"] >= 0 for c in cands)
    assert res["model_selected"] in {c["model"] for c in cands}
    assert res["holdout"]["mae"] == min(c["holdout_mae"] for c in cands)
    assert res["holdout_note"] == f"Model chosen as the best of {len(cands)} on the last 3 periods"
    assert next(c for c in cands if c["model"] == res["model_selected"])["holdout_mae"] == res["holdout"]["mae"]


def test_seasonal_series_selects_a_seasonal_model():
    res = forecast_series(monthly(36, season=120), "month", 3, False)
    assert res["seasonal"] is True and res["model_selected"].startswith("seasonal_")
    plain = [c["holdout_mae"] for c in res["candidates"] if not c["model"].startswith("seasonal_")]
    assert res["holdout"]["mae"] < min(plain)
    assert res["seasonal"] is True and forecast_series(monthly(23, season=120), "month", 3, False)["seasonal"] is False
    assert not any(c["model"].startswith("seasonal_") for c in forecast_series(monthly(23), "month", 3, False)["candidates"])


def test_trend_series_reports_its_model():
    res = forecast_series(monthly(30, trend=25), "month", 3, False)
    assert res["model_selected"] in {c["model"] for c in res["candidates"]}
    assert res["forecast"][2]["value"] > res["history"][-1]["value"]  # the trend continues


def test_flat_series_is_unavailable():
    flat = [{"label": p["label"], "value": 500.0} for p in monthly(20)]
    with pytest.raises(ForecastError) as exc:
        forecast_series(flat, "month", 3, False)
    assert exc.value.reason == "The history is flat, so there is nothing to forecast"


def test_no_warnings_from_the_forecasting_models():
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        forecast_series(monthly(36, season=80), "month", 3, True)


def test_seasonal_considered_flag_tells_tried_from_not_tried():
    short = forecast_series(monthly(24, season=100), "month", 3, False)
    assert short["seasonal_considered"] is False and short["seasonal"] is False
    long_plain = forecast_series(monthly(48, trend=10.0, season=0.0), "month", 3, False)
    assert long_plain["seasonal_considered"] is True
    assert any(c["model"].startswith("seasonal_") for c in long_plain["candidates"])
    seasonal = forecast_series(monthly(48, season=120), "month", 3, False)
    assert seasonal["seasonal_considered"] is True and seasonal["seasonal"] is True
