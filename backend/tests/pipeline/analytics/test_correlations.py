import numpy as np
import pandas as pd

from app.pipeline.analytics.correlations import correlations_stage
from tests.pipeline.analytics.helpers import by_id, col, run, sales_frame


def test_heatmap_and_strongest_pair_scatter():
    df, columns = sales_frame()
    p = run(correlations_stage, df, columns)
    charts = by_id(p)
    assert charts["corr_matrix"]["type"] == "heatmap"
    pair = p["summary"]["pairs"][0]
    assert {pair["x"], pair["y"]} == {"revenue", "margin_pct"} and pair["r"] > 0.8
    assert all(abs(q["r"]) >= 0.3 for q in p["summary"]["pairs"]) and len(p["summary"]["pairs"]) <= 5
    scatters = [c for c in p["charts"] if c["type"] == "scatter"]
    assert len(scatters) == len(p["summary"]["pairs"]) and all(c["contains_points"] for c in scatters)


def test_correlation_ignores_ids():
    df, columns = sales_frame()
    df["numeric_id"] = np.arange(len(df))  # perfectly correlated with row order, but an id
    columns["numeric_id"] = col("id", "customer_id")
    p = run(correlations_stage, df, columns)
    labels = {d["x"] for d in by_id(p)["corr_matrix"]["data"]}
    assert "numeric_id" not in labels and "order_id" not in labels
    assert not any("numeric_id" in (q["x"], q["y"]) for q in p["summary"]["pairs"])


def test_needs_two_numeric_columns():
    df = pd.DataFrame({"a": [1.0, 2, 3, 4], "b": ["x", "y", "x", "y"]})
    p = run(correlations_stage, df, {"a": col("numeric"), "b": col("categorical")})
    assert p == {"charts": [], "summary": {"pairs": []}}


def test_caps_at_15_columns():
    rng = np.random.default_rng(0)
    df = pd.DataFrame({f"m{i}": rng.normal(size=50) for i in range(25)})
    p = run(correlations_stage, df, {c: col("numeric") for c in df})
    assert len({d["x"] for d in by_id(p)["corr_matrix"]["data"]}) == 15
