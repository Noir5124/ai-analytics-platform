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
    assert {d["label"]: d["value"] for d in reg["data"]} == {k: float(f"{v:.6g}") for k, v in expected.items()}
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
    df = pd.DataFrame({"g": ["a", "a", "b", "b"], "score": [1.0, 3.0, 10.0, 20.0]})
    p = run(segments_stage, df, {"g": col("categorical"), "score": col("numeric")})
    chart = by_id(p)["seg_g_score"]
    assert chart["subtitle"] == "Average of score by g"
    assert {d["label"]: d["value"] for d in chart["data"]} == {"a": 2, "b": 15}


def test_primary_measure_falls_back_to_money_then_measure():
    df, columns = sales_frame()
    df = df.rename(columns={"revenue": "sales_amt"})
    columns["sales_amt"] = col("numeric", "price")  # money group, no revenue role
    del columns["revenue"]
    assert "seg_region_sales_amt" in by_id(run(segments_stage, df, columns))
    plain = df.drop(columns=["quantity", "rating", "margin_pct"])
    cols2 = {k: v for k, v in columns.items() if k in plain.columns}
    cols2["sales_amt"] = col("numeric")  # plain measure
    assert "seg_region_sales_amt" in by_id(run(segments_stage, plain, cols2))


def test_segments_cardinality_capped():
    rng = np.random.default_rng(0)
    n = 20_000
    df = pd.DataFrame({"product": [f"SKU-{i}" for i in rng.integers(0, 5000, n)], "revenue": rng.uniform(1, 100, n)})
    columns = {"product": col("categorical"), "revenue": col("numeric", "revenue")}
    p = run(segments_stage, df, columns)
    chart = by_id(p)["seg_product_revenue"]
    assert chart["type"] == "hbar" and len(chart["data"]) == 11 and chart["data"][-1]["label"] == "Other"
    assert len(str(p)) < 200_000
    assert sum(d["value"] for d in chart["data"]) == pytest.approx(df["revenue"].sum(), rel=1e-4)


def test_missing_category_labelled_and_zero_groups_dropped():
    df = pd.DataFrame({"g": ["a", "a", None, "b", "b"], "revenue": [1.0, 2.0, 4.0, np.nan, np.nan]})
    p = run(segments_stage, df, {"g": col("categorical"), "revenue": col("numeric", "revenue")})
    labels = {d["label"]: d["value"] for d in by_id(p)["seg_g_revenue"]["data"]}
    assert labels == {"a": 3, "(missing)": 4}  # b has nothing to sum: omitted, not 0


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
