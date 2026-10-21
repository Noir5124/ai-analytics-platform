import pandas as pd
import pytest

from app.pipeline.analytics.trends import trends_stage
from tests.pipeline.analytics.helpers import by_id, col, run, sales_frame


def test_trends_requires_time_axis():
    df, columns = sales_frame()
    p = run(trends_stage, df.drop(columns="day"), {k: v for k, v in columns.items() if k != "day"})
    assert p["charts"] == [] and p["summary"]["time_column"] is None


def test_monthly_sum_per_period():
    df, columns = sales_frame()
    p = run(trends_stage, df, columns)
    chart = by_id(p)["trend_revenue"]
    assert chart["type"] == "area" and chart["subtitle"] == "Sum of revenue per month"
    expected = df.groupby(df["day"].dt.to_period("M"))["revenue"].sum()
    got = {d["x"]: d["revenue"] for d in chart["data"]}
    assert got["2024-03"] == pytest.approx(expected[pd.Period("2024-03")], rel=1e-5)
    assert p["summary"]["time_column"] == "day" and p["summary"]["granularity"] == "month"
    assert len(p["charts"]) <= 6


def test_mean_for_non_money_measures():
    df, columns = sales_frame()
    chart = by_id(run(trends_stage, df, columns))["trend_margin_pct"]
    assert chart["subtitle"] == "Average of margin_pct per month"
    expected = df.groupby(df["day"].dt.to_period("M"))["margin_pct"].mean()
    assert {d["x"]: d["margin_pct"] for d in chart["data"]}["2024-02"] == pytest.approx(
        expected[pd.Period("2024-02")], rel=1e-5)


def test_partial_last_period_flagged():
    df, columns = sales_frame()
    df = df[df["day"] <= "2024-12-05"]
    p = run(trends_stage, df, columns)
    assert p["summary"]["last_period_partial"] is True and p["summary"]["last_point_partial"] is True
    assert by_id(p)["trend_revenue"]["annotations"][0]["type"] == "partial_last_period"


def test_seasonality_needs_two_years():
    df, columns = sales_frame(n=3000, years=3)
    seas = run(trends_stage, df, columns)["summary"]["seasonality"]
    assert seas["measure"] == "revenue" and len(seas["index"]) == 12
    assert sum(r["index"] for r in seas["index"]) / 12 == pytest.approx(1, rel=1e-3)
    one_year, cols = sales_frame()
    assert "seasonality" not in run(trends_stage, one_year, cols)["summary"]


def test_period_without_values_is_omitted_not_zero():
    days = pd.to_datetime(["2024-01-05"] * 5 + ["2024-03-05"] * 5 + ["2024-06-05"] * 5)
    df = pd.DataFrame({"day": days, "revenue": [1.0, 2, 3, 4, 5] + [None] * 5 + [3.0, 4, 5, 6, 7]})
    p = run(trends_stage, df, {"day": col("datetime", "date"), "revenue": col("numeric", "revenue")})
    assert [d["x"] for d in by_id(p)["trend_revenue"]["data"]] == ["2024-01", "2024-06"]


def test_periods_with_fewer_than_5_values_are_omitted():
    days = pd.to_datetime(["2024-01-05"] * 5 + ["2024-03-05"] * 4 + ["2024-06-05"] * 5)
    df = pd.DataFrame({"day": days, "revenue": [float(i) for i in range(14)]})
    p = run(trends_stage, df, {"day": col("datetime", "date"), "revenue": col("numeric", "revenue")})
    assert [d["x"] for d in by_id(p)["trend_revenue"]["data"]] == ["2024-01", "2024-06"]


def test_dates_outside_the_valid_range_are_ignored_and_counted():
    df, columns = sales_frame()
    clean = run(trends_stage, df, columns)
    assert clean["summary"]["excluded_dates"] == 0
    df.loc[df.index[:3], "day"] = pd.Timestamp("2031-05-01")
    df.loc[df.index[3], "day"] = pd.Timestamp("1850-01-01")
    p = run(trends_stage, df, columns)
    assert p["summary"]["excluded_dates"] == 4 and p["summary"]["granularity"] == "month"
    assert p["summary"]["last_period"] <= "2024-12"


def test_no_axis_still_reports_ignored_dates():
    df = pd.DataFrame({"day": pd.to_datetime(["2031-05-01"] * 6), "revenue": 1.0})
    p = run(trends_stage, df, {"day": col("datetime", "date"), "revenue": col("numeric", "revenue")})
    assert p["charts"] == [] and p["summary"]["excluded_dates"] == 6


def test_truncated_to_last_60_periods_reports_chart_start():
    cols = {"day": col("datetime", "date"), "revenue": col("numeric", "revenue")}
    long = pd.DataFrame({"day": pd.date_range("2000-01-01", "2024-12-31", freq="7D")})
    long["revenue"] = range(len(long))
    q = run(trends_stage, long, cols)
    chart = by_id(q)["trend_revenue"]
    assert q["summary"]["granularity"] == "quarter"
    assert q["summary"]["truncated"] is True and q["summary"]["total_periods"] == 100
    assert len(chart["data"]) == 60 and q["summary"]["first_period"] == chart["data"][0]["x"]
    assert q["summary"]["first_period_partial"] is False
    short = run(trends_stage, long[long["day"] >= "2015-01-01"], cols)
    assert short["summary"]["truncated"] is False and short["summary"]["total_periods"] == 40


def test_partial_first_period_flagged():
    df, columns = sales_frame()
    df = df[df["day"] >= "2024-01-28"]
    p = run(trends_stage, df, columns)
    assert p["summary"]["first_period_partial"] is True
    assert by_id(p)["trend_revenue"]["annotations"][0]["type"] == "partial_first_period"
    full, cols = sales_frame()
    assert run(trends_stage, full, cols)["summary"]["first_period_partial"] is False
