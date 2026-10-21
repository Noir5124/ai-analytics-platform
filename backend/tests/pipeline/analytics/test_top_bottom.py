import numpy as np
import pandas as pd

from app.pipeline.analytics.top_bottom import top_bottom_stage
from tests.pipeline.analytics.helpers import by_id, col, run


def _frame(k):
    rng = np.random.default_rng(0)
    df = pd.DataFrame({"city": [f"c{i % k}" for i in range(k * 20)], "revenue": rng.uniform(1, 100, k * 20)})
    return df, {"city": col("categorical"), "revenue": col("numeric", "revenue")}


def test_top_and_bottom_10():
    df, columns = _frame(40)
    charts = by_id(run(top_bottom_stage, df, columns))
    top, bottom = charts["top_city_revenue"], charts["bottom_city_revenue"]
    sums = df.groupby("city")["revenue"].sum().sort_values()
    assert [d["label"] for d in top["data"]] == list(sums.index[::-1][:10])
    assert [d["label"] for d in bottom["data"]] == list(sums.index[:10])
    assert top["type"] == bottom["type"] == "hbar" and top["subtitle"] == "Sum of revenue by city, highest 10"
    assert bottom["subtitle"] == "Sum of revenue by city, lowest 10"


def test_small_cardinality_does_not_overlap():
    df, columns = _frame(6)
    charts = by_id(run(top_bottom_stage, df, columns))
    top = {d["label"] for d in charts["top_city_revenue"]["data"]}
    bottom = {d["label"] for d in charts["bottom_city_revenue"]["data"]}
    assert len(top) == len(bottom) == 3 and not top & bottom


def test_single_category_skipped_and_cap_4():
    df, columns = _frame(1)
    assert run(top_bottom_stage, df, columns)["charts"] == []
    rng = np.random.default_rng(0)
    df = pd.DataFrame({"revenue": rng.uniform(1, 9, 200)})
    columns = {"revenue": col("numeric", "revenue")}
    for i in range(6):
        df[f"d{i}"] = rng.choice(list("abcdef"), 200)
        columns[f"d{i}"] = col("categorical")
    assert len(run(top_bottom_stage, df, columns)["charts"]) == 8


def test_small_groups_never_ranked():
    rng = np.random.default_rng(0)
    cats = [f"big{i}" for i in range(6) for _ in range(20)] + ["tiny"] * 4
    df = pd.DataFrame({"city": cats, "revenue": rng.uniform(1, 100, len(cats))})
    df.loc[df.city == "tiny", "revenue"] = 1e6  # would be the top city if it were ranked
    charts = by_id(run(top_bottom_stage, df, {"city": col("categorical"), "revenue": col("numeric", "revenue")}))
    shown = {d["label"] for c in charts.values() for d in c["data"]}
    assert "tiny" not in shown and len(charts["top_city_revenue"]["data"]) == 3  # k from the 6 remaining groups
