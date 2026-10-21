import numpy as np
import pandas as pd
import pytest

from app.pipeline.analytics.segments import segments_stage
from tests.pipeline.analytics.helpers import by_id, col, run, sales_frame


def test_sum_for_money_roles():
    df, columns = sales_frame()
    reg = by_id(run(segments_stage, df, columns))["seg_region_revenue"]
    expected = df.groupby("region")["revenue"].sum()
    assert reg["subtitle"] == "Sum of revenue by region"
    assert {d["label"]: d["value"] for d in reg["data"]} == {k: float(f"{v:.10g}") for k, v in expected.items()}
    assert reg["type"] == "donut"  # 4 non-negative parts


def test_mean_for_other_roles():
    df, columns = sales_frame()
    columns["revenue"] = col("numeric", "rating")  # a people-group role: averaged, never summed
    columns["rating"] = col("numeric")
    # primary measure is now the first measure column
    chart = by_id(run(segments_stage, df.drop(columns=["quantity"]),
                      {k: v for k, v in columns.items() if k != "quantity"}))
    seg = next(c for c in chart.values() if c["id"].startswith("seg_region_"))
    assert seg["subtitle"].startswith("Average of ") and seg["type"] == "hbar"


def test_mean_value_matches_groupby_mean():
    df = pd.DataFrame({"g": ["a"] * 6 + ["b"] * 6, "score": [1.0, 3.0] * 3 + [10.0, 20.0] * 3})
    p = run(segments_stage, df, {"g": col("categorical"), "score": col("numeric")})
    chart = by_id(p)["seg_g_score"]
    assert chart["subtitle"] == "Average of score by g"
    assert {d["label"]: d["value"] for d in chart["data"]} == {"a": 2, "b": 15}


def test_non_additive_roles_are_averaged_additive_summed():
    df, columns = sales_frame()
    price = df.assign(price=df["revenue"]).drop(columns=["revenue"])
    cols = {**{k: v for k, v in columns.items() if k != "revenue"}, "price": col("numeric", "price")}
    chart = by_id(run(segments_stage, price, cols))["seg_region_price"]
    assert chart["subtitle"] == "Average of price by region" and chart["unit"] == "currency"
    got = {d["label"]: d["value"] for d in chart["data"]}
    assert got["north"] == pytest.approx(df.loc[df.region == "north", "revenue"].mean(), rel=1e-6)
    rev = by_id(run(segments_stage, df, columns))["seg_region_revenue"]
    assert rev["subtitle"].startswith("Sum of")


def test_margin_is_not_labelled_currency():
    df, columns = sales_frame()
    m = df.assign(margin=df["margin_pct"]).drop(columns=["revenue"])
    cols = {**{k: v for k, v in columns.items() if k != "revenue"}, "margin": col("numeric", "margin")}
    chart = by_id(run(segments_stage, m, cols))["seg_region_margin"]
    assert "unit" not in chart and chart["subtitle"].startswith("Average of")


def test_near_unique_dimension_is_not_used():
    rng = np.random.default_rng(0)
    df = pd.DataFrame({"customer_name": [f"Customer {i}" for i in range(300)], "revenue": rng.uniform(1, 9, 300),
                       "region": rng.choice(["n", "s"], 300)})
    columns = {"customer_name": col("categorical"), "revenue": col("numeric", "revenue"),
               "region": col("categorical")}
    p = run(segments_stage, df, columns)
    assert set(by_id(p)) == {"seg_region_revenue"} and "Customer" not in str(p)
    many = pd.DataFrame({"k": [f"k{i % 250}" for i in range(5000)], "revenue": rng.uniform(1, 9, 5000)})
    assert run(segments_stage, many, {"k": col("categorical"), "revenue": col("numeric", "revenue")})["charts"] == []


def test_small_groups_folded_into_other():
    rng = np.random.default_rng(0)
    cats = ["big1"] * 50 + ["big2"] * 50 + ["tiny1"] * 2 + ["tiny2"] * 3 + ["tiny3"] * 4
    df = pd.DataFrame({"g": cats, "revenue": rng.uniform(1, 9, len(cats))})
    p = run(segments_stage, df, {"g": col("categorical"), "revenue": col("numeric", "revenue")})
    data = {d["label"]: d["value"] for d in by_id(p)["seg_g_revenue"]["data"]}
    assert set(data) == {"big1", "big2", "Other"}
    assert data["Other"] == pytest.approx(df.loc[df.g.str.startswith("tiny"), "revenue"].sum(), rel=1e-8)
    alone = pd.DataFrame({"g": ["a"] * 20 + ["b"] * 20 + ["x"] * 2 + ["y"] * 2, "revenue": 1.0 + np.arange(44) % 7})
    p2 = run(segments_stage, alone, {"g": col("categorical"), "revenue": col("numeric", "revenue")})
    assert {d["label"] for d in by_id(p2)["seg_g_revenue"]["data"]} == {"a", "b"}  # leftover of 4 rows: omitted


def test_primary_measure_falls_back_to_money_then_measure():
    df, columns = sales_frame()
    df = df.rename(columns={"revenue": "sales_amt"})
    columns["sales_amt"] = col("numeric", "price")  # money group, no revenue role
    del columns["revenue"]
    price_chart = by_id(run(segments_stage, df, columns))["seg_region_sales_amt"]
    assert price_chart["subtitle"].startswith("Average of")  # price is not additive
    plain = df.drop(columns=["quantity", "rating", "margin_pct"])
    cols2 = {k: v for k, v in columns.items() if k in plain.columns}
    cols2["sales_amt"] = col("numeric")  # plain measure
    assert "seg_region_sales_amt" in by_id(run(segments_stage, plain, cols2))


def test_segments_cardinality_capped():
    rng = np.random.default_rng(0)
    n = 20_000
    df = pd.DataFrame({"product": [f"SKU-{i}" for i in rng.integers(0, 150, n)], "revenue": rng.uniform(1, 100, n)})
    columns = {"product": col("categorical"), "revenue": col("numeric", "revenue")}
    p = run(segments_stage, df, columns)
    chart = by_id(p)["seg_product_revenue"]
    assert chart["type"] == "hbar" and len(chart["data"]) == 11 and chart["data"][-1]["label"] == "Other"
    assert len(str(p)) < 200_000
    assert sum(d["value"] for d in chart["data"]) == pytest.approx(df["revenue"].sum(), rel=1e-6)


def test_missing_category_labelled_and_zero_groups_dropped():
    df = pd.DataFrame({"g": ["a"] * 6 + [None] * 5 + ["b"] * 5, "revenue": [1.0] * 5 + [2.0] + [2.0] * 4 + [4.0] + [np.nan] * 5})
    p = run(segments_stage, df, {"g": col("categorical"), "revenue": col("numeric", "revenue")})
    labels = {d["label"]: d["value"] for d in by_id(p)["seg_g_revenue"]["data"]}
    assert labels == {"a": 7, "(missing)": 12}  # b has nothing to sum: omitted, not 0


def test_no_measure_gives_no_charts():
    df, columns = sales_frame()
    dims = {k: v for k, v in columns.items() if v["type"] in ("categorical", "id")}
    assert run(segments_stage, df[list(dims)], dims)["charts"] == []


def test_dimension_cap_prefers_moderate_cardinality():
    rng = np.random.default_rng(0)
    df = pd.DataFrame({"revenue": rng.uniform(1, 9, 300), "big": [f"k{i}" for i in range(300)]})
    columns = {"revenue": col("numeric", "revenue"), "big": col("categorical")}
    for i in range(7):
        df[f"d{i}"] = rng.choice(["a", "b", "c"], 300)
        columns[f"d{i}"] = col("categorical")
    ids = set(by_id(run(segments_stage, df, columns)))
    assert len(ids) == 6 and "seg_big_revenue" not in ids


def test_existing_other_category_merges_into_the_pool():
    rng = np.random.default_rng(0)
    cats = ["big"] * 50 + ["Other"] * 20 + ["tiny1"] * 2 + ["tiny2"] * 3
    df = pd.DataFrame({"g": cats, "revenue": rng.uniform(1, 9, len(cats))})
    p = run(segments_stage, df, {"g": col("categorical"), "revenue": col("numeric", "revenue")})
    chart = by_id(p)["seg_g_revenue"]
    labels = [d["label"] for d in chart["data"]]
    assert sorted(labels) == ["Other", "big"]  # one Other, not two
    other = next(d["value"] for d in chart["data"] if d["label"] == "Other")
    assert other == pytest.approx(df.loc[df.g != "big", "revenue"].sum(), rel=1e-8)


def test_more_than_half_unique_dimension_is_not_a_grouping():
    from app.pipeline.analytics.common import dimension_columns
    df = pd.DataFrame({"half": [f"h{i % 50}" for i in range(100)], "most": [f"m{i % 60}" for i in range(100)],
                       "revenue": np.arange(100.0)})
    columns = {"half": col("categorical"), "most": col("categorical"), "revenue": col("numeric", "revenue")}
    assert dimension_columns(df, columns) == ["half"]  # 60 of 100 rows distinct is near-identifying; 50 is not
