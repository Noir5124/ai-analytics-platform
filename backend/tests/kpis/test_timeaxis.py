import pandas as pd
import pytest

from app.kpis.formula import parse_formula
from app.kpis.timeaxis import excluded_dates, parse_times, period_series, pick_time_column, resolve_time_axis


def cols(**roles):
    return {n: {"type": "datetime", "role": r} for n, r in roles.items()}


def test_pick_prefers_date_role_then_specific_order():
    assert pick_time_column(cols(a="ship_date", b="date", c="discharge_date")) == "b"
    assert pick_time_column(cols(a="discharge_date", b="ship_date")) == "b"
    assert pick_time_column(cols(a="due_date", b="admission_date")) == "b"
    assert pick_time_column({"x": {"type": "numeric", "role": "revenue"}}) is None


def test_one_off_event_dates_are_not_a_time_axis():
    assert pick_time_column(cols(a="hire_date")) is None
    assert pick_time_column(cols(a="due_date")) is None
    assert pick_time_column(cols(a="hire_date", b="due_date", c="discharge_date")) == "c"


def frame(start, days):
    t = pd.date_range(start, periods=days, freq="D")
    return pd.DataFrame({"d": t, "revenue": 1.0})


@pytest.mark.parametrize("days,expected", [(60, "week"), (400, "month"), (5 * 365, "quarter")])
def test_granularity_rules(days, expected):
    df = frame("2022-01-01", days)
    assert resolve_time_axis(df, cols(d="date")) == ("d", expected)


def test_no_time_column_or_all_missing():
    df = frame("2022-01-01", 10)
    assert resolve_time_axis(df.drop(columns="d"), cols(d="date")) == (None, None)
    df["d"] = pd.NaT
    assert resolve_time_axis(df, cols(d="date")) == (None, None)


F = parse_formula("sum(revenue)")
RC = {"revenue": "revenue"}


def between(start, end):
    return pd.DataFrame({"d": pd.date_range(start, end, freq="D"), "revenue": 1.0})


def test_partial_last_period_flagged():
    res = period_series(between("2023-01-01", "2024-03-06"), "d", F, RC)  # 6 of 31 days of March
    assert res["granularity"] == "month" and res["last_period_partial"] is True
    assert res["last_point_partial"] is True  # the partial March is the last point returned
    assert res["periods"][-1] == {"label": "2024-03", "value": 6.0}
    assert res["delta"] == 29.0 - 31.0  # Feb vs Jan: the partial March is not compared
    assert res["delta_periods"] == ["2024-01", "2024-02"]


def test_complete_last_period_not_partial():
    res = period_series(between("2023-01-01", "2024-02-29"), "d", F, RC)
    assert res["last_period_partial"] is False and res["last_point_partial"] is False
    assert res["delta"] == -2.0 and res["delta_pct"] == pytest.approx(-2 / 31 * 100)  # Feb 29 days vs Jan 31
    assert res["delta_periods"] == ["2024-01", "2024-02"]


def test_threshold_is_80_percent_of_period():
    assert period_series(between("2023-01-01", "2024-03-25"), "d", F, RC)["last_period_partial"] is False  # 25/31
    assert period_series(between("2023-01-01", "2024-03-24"), "d", F, RC)["last_period_partial"] is True  # 24/31


def test_last_12_periods_only():
    res = period_series(between("2022-01-01", "2024-09-30"), "d", F, RC)
    assert len(res["periods"]) == 12 and res["periods"][0]["label"] == "2023-10"


def test_quarter_and_week_labels():
    q = period_series(between("2019-01-01", "2024-06-30"), "d", F, RC)
    assert q["granularity"] == "quarter" and q["periods"][-1]["label"] == "2024-Q2"
    w = period_series(between("2024-01-01", "2024-02-18"), "d", F, RC)
    assert w["granularity"] == "week" and w["periods"][0]["label"] == "2024-01-01"  # a Monday


def test_gap_means_no_delta():
    df = between("2023-10-01", "2024-02-29")
    contiguous = period_series(df, "d", F, RC)
    assert contiguous["delta"] is not None
    gapped = period_series(df[~df["d"].between("2024-01-01", "2024-01-31")], "d", F, RC)
    assert gapped["delta"] is None and gapped["delta_pct"] is None


def test_no_dates_returns_none():
    df = between("2022-01-01", "2022-01-05")
    df["d"] = pd.NaT
    assert period_series(df, "d", F, RC) is None


def test_partial_last_period_needs_two_complete_periods_for_a_delta():
    res = period_series(between("2024-01-01", "2024-01-12"), "d", F, RC)  # week 1 complete, week 2 has 5 of 7 days
    assert res["last_period_partial"] is True and len(res["periods"]) == 2
    assert res["delta"] is None and res["delta_periods"] is None
    apart = pd.concat([between("2024-01-01", "2024-01-31"), between("2024-03-01", "2024-04-09")], ignore_index=True)
    res = period_series(apart, "d", F, RC)  # complete Jan and Mar are not neighbours
    assert res["last_period_partial"] is True and res["delta"] is None


def test_periods_with_fewer_than_5_rows_are_omitted():
    df = pd.concat([between("2024-01-01", "2024-03-31"), between("2024-04-01", "2024-04-03")], ignore_index=True)
    res = period_series(df, "d", F, RC)
    assert [p["label"] for p in res["periods"]] == ["2024-01", "2024-02", "2024-03"]
    assert res["last_period_partial"] is True and res["last_point_partial"] is False  # partial April was omitted
    assert res["skipped_last_period"] is False and res["last_period_partial"] is True  # early data, not a gap
    assert res["delta_periods"] == ["2024-02", "2024-03"]
    sparse = pd.concat([between("2024-01-01", "2024-02-29"), pd.DataFrame(
        {"d": pd.to_datetime(["2024-03-01", "2024-03-15", "2024-03-31"]), "revenue": 1.0})], ignore_index=True)
    res = period_series(sparse, "d", F, RC)  # March is complete but thin: a real gap
    assert res["skipped_last_period"] is True and res["delta"] is None and res["last_period_partial"] is False
    df = pd.concat([between("2023-12-01", "2024-01-31"), between("2024-02-01", "2024-02-03"),
                    between("2024-03-01", "2024-03-31")], ignore_index=True)
    assert [p["label"] for p in period_series(df, "d", F, RC)["periods"]] == ["2023-12", "2024-01", "2024-03"]


def test_dates_outside_the_valid_range_are_ignored():
    df = between("2024-01-01", "2024-02-25")
    stretched = pd.concat([df, pd.DataFrame({"d": pd.to_datetime(["2031-05-01", "1850-01-01"]), "revenue": 1.0})],
                          ignore_index=True)
    assert resolve_time_axis(stretched, cols(d="date")) == ("d", "week") == resolve_time_axis(df, cols(d="date"))
    assert parse_times(stretched, "d").notna().sum() == len(df)
    assert excluded_dates(stretched, cols(d="date")) == 2 and excluded_dates(df, cols(d="date")) == 0
    res = period_series(stretched, "d", F, RC)
    assert res["granularity"] == "week" and res["delta"] is not None
    only_bad = pd.DataFrame({"d": pd.to_datetime(["2031-05-01"] * 6), "revenue": 1.0})
    assert resolve_time_axis(only_bad, cols(d="date")) == (None, None)
    assert excluded_dates(only_bad, cols(d="date")) == 6
