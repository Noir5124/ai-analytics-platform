import json

import numpy as np
import pandas as pd
import pytest

from app.datasets.reader import read_dataframe
from app.kpis import engine
from app.kpis.engine import compute_kpis
from app.kpis.formula import parse_formula
from app.kpis.templates import KpiDef
from app.pipeline.clean import clean_dataframe
from app.pipeline.profile import profile_dataframe
from tests.conftest import sample_path


def col(type_, role=None):
    return {"type": type_, "role": role, "confidence": 0.9, "usage": "kpi_role" if role else "measure"}


def by_id(kpis):
    return {k["id"]: k for k in kpis}


def finance_frame(n=120, with_date=True):
    rng = np.random.default_rng(1)
    df = pd.DataFrame({
        "revenue": rng.uniform(50, 150, n).round(2),
        "expense": rng.uniform(10, 60, n).round(2),
        "category": rng.choice(["a", "b", "c"], n),
    })
    columns = {"revenue": col("numeric", "revenue"), "expense": col("numeric", "cost"),
               "category": col("categorical", "category")}
    if with_date:
        df["day"] = pd.date_range("2024-01-01", periods=n, freq="D")
        columns["day"] = col("datetime", "date")
    return df, columns


def test_kpi_computed_with_evidence():
    df, columns = finance_frame()
    k = by_id(compute_kpis(df, columns, ["finance"]))
    rev = k["total_revenue"]
    assert rev["status"] == "ok" and rev["value"] == pytest.approx(df["revenue"].sum(), rel=1e-5)
    assert rev["formula"] == "sum(revenue)" and rev["columns_used"] == ["revenue"] and rev["row_count"] == 120
    assert set(k["net_profit"]["columns_used"]) == {"revenue", "expense"}
    assert k["transaction_count"]["value"] == 120


def test_kpi_unavailable_missing_role():
    df, columns = finance_frame()
    k = by_id(compute_kpis(df, columns, ["finance"]))
    assert k["recorded_profit"]["status"] == "unavailable" and k["recorded_profit"]["reason"] == "missing profit"
    assert "value" not in k["recorded_profit"]
    # a role whose column was dropped by cleaning counts as missing
    k2 = by_id(compute_kpis(df.drop(columns="expense"), columns, ["finance"]))
    assert k2["total_cost"]["reason"] == "missing cost"


def test_kpi_ambiguous_multi_role():
    df, columns = finance_frame()
    df["tax"] = 1.0
    columns["tax"] = col("numeric", "cost")
    k = by_id(compute_kpis(df, columns, ["finance"]))
    assert k["total_cost"]["status"] == "unavailable"
    assert k["total_cost"]["reason"] == "ambiguous: 2 cost columns (expense, tax) — keep one in roles review"
    assert k["total_revenue"]["status"] == "ok"  # unrelated KPIs unaffected


def test_all_missing_roles_listed():
    df, columns = finance_frame()
    k = by_id(compute_kpis(df, columns, ["marketing"]))
    assert k["ctr"]["reason"] == "missing clicks, impressions"


def test_kpi_without_time_axis():
    df, columns = finance_frame(with_date=False)
    k = by_id(compute_kpis(df, columns, ["finance"]))["total_revenue"]
    assert k["status"] == "ok" and k["value"] > 0
    assert not {"delta", "delta_pct", "sparkline", "period_labels", "granularity", "last_period_partial", "last_point_partial"} & set(k)


def test_time_fields_present_with_date():
    df, columns = finance_frame(n=200)
    k = by_id(compute_kpis(df, columns, ["finance"]))["total_revenue"]
    assert k["granularity"] == "month" and len(k["sparkline"]) == len(k["period_labels"]) >= 2
    assert k["last_period_partial"] is True and k["last_point_partial"] is True and "delta" in k


def test_group_top_items():
    df, columns = finance_frame()
    g = by_id(compute_kpis(df, columns, ["finance"]))["total_revenue"]["group"]
    assert g["by"] == "category" and {i["label"] for i in g["items"]} == {"a", "b", "c"}
    values = [i["value"] for i in g["items"]]
    assert values == sorted(values, reverse=True)


def test_group_skipped_when_too_many_values():
    df, columns = finance_frame(n=500)
    df["cat2"] = [f"c{i}" for i in range(500)]
    columns["category"] = col("categorical", None)
    columns["cat2"] = col("categorical", "category")
    assert "group" not in by_id(compute_kpis(df, columns, ["finance"]))["total_revenue"]


def test_division_by_zero_unavailable():
    df, columns = finance_frame()
    df["revenue"] = 0.0
    k = by_id(compute_kpis(df, columns, ["finance"]))["profit_margin"]
    assert k["status"] == "unavailable" and k["reason"] == "not computable: division by zero"


def test_target_status(monkeypatch):
    df, columns = finance_frame()

    def kpi(id_, direction, target):
        return KpiDef(id_, id_, "d", "mean(revenue)", parse_formula("mean(revenue)"), "currency", direction, target)

    kpis = [kpi("hi", "higher_is_better", 1000.0), kpi("hi_ok", "higher_is_better", 1.0),
            kpi("lo", "lower_is_better", 1000.0), kpi("neutral", "neutral", 1.0)]
    monkeypatch.setattr(engine, "load_kpis", lambda niches: kpis)
    k = by_id(compute_kpis(df, columns, ["finance"]))
    assert k["hi"]["target_status"] == "off_track" and k["hi"]["target"] == 1000.0
    assert k["hi_ok"]["target_status"] == "on_track"
    assert k["lo"]["target_status"] == "on_track"
    assert "target_status" not in k["neutral"]


def test_kpi_payload_has_no_raw_values():
    df, columns = finance_frame()
    df["order_id"] = [f"ORD-{i:05d}" for i in range(len(df))]
    columns["order_id"] = col("id", "order_id")
    payload = json.dumps(compute_kpis(df, columns, ["finance"]), allow_nan=False)
    assert "ORD-" not in payload
    for k in json.loads(payload):
        assert len(k.get("sparkline", [])) <= 12 and len(k.get("group", {}).get("items", [])) <= 10


def test_values_rounded_to_six_significant_digits():
    df, columns = finance_frame()
    df["revenue"] = 1 / 3
    assert by_id(compute_kpis(df, columns, ["finance"]))["avg_transaction_value"]["value"] == 0.333333


def test_on_time_rate_on_logistics_sample():
    raw = read_dataframe(sample_path("delivery_logistics.csv").read_bytes(), "csv")
    columns = profile_dataframe(raw, ["delivery_logistics"])["columns"]
    cleaned, _ = clean_dataframe(raw, columns)
    kpis = by_id(compute_kpis(cleaned, columns, ["delivery_logistics"]))
    both = cleaned[["delivery_hours", "sla_hours"]].notna().all(axis=1)
    expected = (cleaned.loc[both, "delivery_hours"] <= cleaned.loc[both, "sla_hours"]).mean() * 100
    k = kpis["on_time_rate"]
    assert k["status"] == "ok" and k["value"] == pytest.approx(expected, rel=1e-5)
    assert set(k["columns_used"]) == {"delivery_hours", "sla_hours"}
    assert k["granularity"] in {"week", "month", "quarter"}  # ship_date is the time axis here
    assert kpis["late_rate"]["reason"] == "missing late_flag"
    assert kpis["cost_per_km"]["status"] == "ok"
    json.dumps(list(kpis.values()), allow_nan=False)


def test_empty_frame_kpi_unavailable_no_data():
    df, columns = finance_frame()
    k = by_id(compute_kpis(df.iloc[0:0], columns, ["finance"]))
    assert k["total_revenue"]["status"] == "unavailable" and k["total_revenue"]["reason"] == "not computable: no data"


def test_all_missing_column_unavailable_not_zero():
    df, columns = finance_frame()
    df["revenue"] = np.nan
    k = by_id(compute_kpis(df, columns, ["finance"]))["total_revenue"]
    assert k["status"] == "unavailable" and "value" not in k


def test_groups_without_data_omitted():
    df, columns = finance_frame()
    df.loc[df["category"] == "a", "revenue"] = np.nan
    items = by_id(compute_kpis(df, columns, ["finance"]))["total_revenue"]["group"]["items"]
    assert {i["label"] for i in items} == {"b", "c"}


def test_one_bad_kpi_cannot_kill_the_stage(monkeypatch):
    df, columns = finance_frame()
    bad = KpiDef("bad", "Bad", "d", "sum(revenue)", parse_formula("sum(revenue)"), "currency", "neutral")
    good = KpiDef("good", "Good", "d", "count()", parse_formula("count()"), "count", "neutral")
    monkeypatch.setattr(engine, "load_kpis", lambda niches: [bad, good])
    monkeypatch.setattr(engine, "evaluate", lambda *a: (_ for _ in ()).throw(RuntimeError("boom")))
    k = by_id(compute_kpis(df, columns, ["finance"]))
    assert k["bad"]["reason"] == "not computable: evaluation error"
    assert k["good"]["status"] in {"ok", "unavailable"}


def test_string_in_numeric_comparison_is_unavailable(monkeypatch):
    df, columns = finance_frame()
    kpi = KpiDef("cmp", "C", "d", "share(revenue < 's')", parse_formula("share(revenue < 's')"), "percent", "neutral")
    monkeypatch.setattr(engine, "load_kpis", lambda niches: [kpi])
    k = compute_kpis(df, columns, ["finance"])[0]
    assert k["status"] == "unavailable" and k["reason"].startswith("not computable")


def test_row_count_respects_where(monkeypatch):
    df, columns = finance_frame()
    f = "sum(revenue, where=category == 'a')"
    kpi = KpiDef("w", "W", "d", f, parse_formula(f), "currency", "neutral")
    monkeypatch.setattr(engine, "load_kpis", lambda niches: [kpi])
    k = compute_kpis(df, columns, ["finance"])[0]
    assert k["row_count"] == int((df["category"] == "a").sum())


def test_skipped_last_period_flagged(monkeypatch):
    df, columns = finance_frame(n=213)  # ends 2024-07-31: July is complete but has no revenue
    df.loc[df["day"] >= "2024-07-01", "revenue"] = np.nan
    f = "sum(revenue)"
    kpi = KpiDef("s", "S", "d", f, parse_formula(f), "currency", "neutral")
    monkeypatch.setattr(engine, "load_kpis", lambda niches: [kpi])
    k = compute_kpis(df, columns, ["finance"])[0]
    assert k["status"] == "ok" and k["skipped_last_period"] is True
    assert k["last_period_partial"] is False and "delta" not in k


def test_partial_last_period_without_data_compares_complete_periods(monkeypatch):
    df, columns = finance_frame(n=200)
    df.loc[df["day"] >= "2024-07-01", "revenue"] = np.nan  # no revenue yet in the unfinished July
    f = "sum(revenue)"
    kpi = KpiDef("s", "S", "d", f, parse_formula(f), "currency", "neutral")
    monkeypatch.setattr(engine, "load_kpis", lambda niches: [kpi])
    k = compute_kpis(df, columns, ["finance"])[0]
    assert k["last_period_partial"] is True and "skipped_last_period" not in k
    assert k["delta_periods"] == ["2024-05", "2024-06"]


def test_small_groups_are_pooled_into_other(monkeypatch):
    df, columns = finance_frame(n=100)
    df["category"] = ["a"] * 50 + ["b"] * 40 + ["c"] * 3 + ["d"] * 2 + ["e"] * 5
    g = by_id(compute_kpis(df, columns, ["finance"]))["total_revenue"]["group"]
    labels = {i["label"]: i["value"] for i in g["items"]}
    assert set(labels) == {"a", "b", "e", "Other"}  # c + d (5 rows) become one pooled group
    assert labels["Other"] == pytest.approx(df.loc[df.category.isin(["c", "d"]), "revenue"].sum(), rel=1e-5)
    df["category"] = ["a"] * 50 + ["b"] * 46 + ["c"] * 3 + ["d"]
    g = by_id(compute_kpis(df, columns, ["finance"]))["total_revenue"]["group"]
    assert {i["label"] for i in g["items"]} == {"a", "b"}  # 4 pooled rows are still too few: dropped


def test_existing_other_category_merges_with_pooled_groups():
    df, columns = finance_frame(n=100)
    df["category"] = ["a"] * 60 + ["Other"] * 30 + ["c"] * 6 + ["d"] * 4
    items = by_id(compute_kpis(df, columns, ["finance"]))["total_revenue"]["group"]["items"]
    labels = [i["label"] for i in items]
    assert sorted(labels) == ["Other", "a", "c"]
    other = next(i for i in items if i["label"] == "Other")
    assert other["value"] == pytest.approx(df.loc[df.category.isin(["Other", "d"]), "revenue"].sum(), rel=1e-5)


def test_imputed_values_counted_from_flags_and_cleaning_log():
    df, columns = finance_frame(n=100)
    df["revenue_was_missing"] = [i < 7 for i in range(100)]
    k = by_id(compute_kpis(df, columns, ["finance"], impute_counts={"revenue": 99, "expense": 3}))
    assert k["total_revenue"]["imputed_values"] == 7  # exact, from the flag column
    assert k["total_cost"]["imputed_values"] == 3  # no flag: cleaning's own per-column count
    assert k["net_profit"]["imputed_values"] == 10
    assert k["transaction_count"]["imputed_values"] == 0
    k = by_id(compute_kpis(df, columns, ["finance"]))
    assert k["total_cost"]["imputed_values"] == 0


def test_imputed_values_only_within_matched_rows(monkeypatch):
    df, columns = finance_frame(n=100)
    df["revenue_was_missing"] = [i < 10 for i in range(100)]
    f = "sum(revenue, where=category == 'zzz')"
    kpi = KpiDef("w", "W", "d", f, parse_formula(f), "currency", "neutral")
    monkeypatch.setattr(engine, "load_kpis", lambda niches: [kpi])
    df.loc[df.index[:3], "category"] = "zzz"
    k = compute_kpis(df, columns, ["finance"])[0]
    assert k["row_count"] == 3 and k["imputed_values"] == 3


def test_count_with_no_matching_rows_is_a_real_zero(monkeypatch):
    df, columns = finance_frame()
    f = "count(where=category == 'zzz')"
    kpi = KpiDef("c", "C", "d", f, parse_formula(f), "count", "neutral")
    monkeypatch.setattr(engine, "load_kpis", lambda niches: [kpi])
    k = compute_kpis(df, columns, ["finance"])[0]
    assert k["status"] == "ok" and k["value"] == 0 and k["row_count"] == 0
    g = "sum(revenue, where=category == 'zzz')"  # a sum over nothing is still not a number
    monkeypatch.setattr(engine, "load_kpis", lambda niches: [KpiDef("s", "S", "d", g, parse_formula(g), "currency", "neutral")])
    assert compute_kpis(df, columns, ["finance"])[0]["status"] == "unavailable"


def test_partial_last_period_compares_complete_periods():
    df, columns = finance_frame(n=200)  # 2024-01-01 .. 2024-07-18: July is partial
    k = by_id(compute_kpis(df, columns, ["finance"]))["total_revenue"]
    assert k["last_period_partial"] is True and k["delta_periods"] == ["2024-05", "2024-06"]
    month = df["day"].dt.to_period("M")
    sums = df.groupby(month)["revenue"].sum()
    assert k["delta"] == pytest.approx(sums[pd.Period("2024-06")] - sums[pd.Period("2024-05")], rel=1e-4)
    assert k["sparkline"][-1] == pytest.approx(sums[pd.Period("2024-07")], rel=1e-5)  # the partial point stays


def test_thin_periods_are_left_out_of_the_sparkline():
    df, columns = finance_frame(n=200)
    df = df[~((df["day"] >= "2024-03-04") & (df["day"] <= "2024-03-31"))]  # March keeps 3 rows
    k = by_id(compute_kpis(df, columns, ["finance"]))["total_revenue"]
    assert "2024-03" not in k["period_labels"] and "delta" in k


def test_time_axis_can_be_passed_in(monkeypatch):
    df, columns = finance_frame(n=200)
    calls = []
    monkeypatch.setattr(engine, "resolve_time_axis", lambda *a: calls.append(a) or ("day", "month"))
    compute_kpis(df, columns, ["finance"], time_axis=("day", "month"))
    assert calls == []
    compute_kpis(df, columns, ["finance"])
    assert len(calls) == 1
