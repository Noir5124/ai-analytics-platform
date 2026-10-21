import numpy as np
import pandas as pd

from app.pipeline.analytics.distributions import distributions_stage
from tests.pipeline.analytics.helpers import by_id, col, run, sales_frame


def test_histogram_and_box_per_numeric_column():
    df, columns = sales_frame()
    p = run(distributions_stage, df, columns)
    charts = by_id(p)
    assert {"dist_revenue_hist", "dist_revenue_box"} <= set(charts)
    assert "dist_order_id_hist" not in charts and "dist_region_hist" not in charts
    s = p["summary"]["revenue"]
    assert set(s) == {"mean", "median", "std", "min", "max", "skew"}
    assert s["mean"] == float(f"{df['revenue'].mean():.10g}")


def test_skips_cleaning_columns_excluded_and_constants():
    df, columns = sales_frame()
    df["revenue_was_missing"] = 0
    df["is_outlier_revenue"] = False
    df["const"] = 5.0
    columns["const"] = col("numeric")
    columns["revenue_was_missing"] = col("numeric")
    p = run(distributions_stage, df, columns)
    assert not any("was_missing" in k or "is_outlier" in k or k == "const" for k in p["summary"])


def test_max_12_columns_role_first():
    rng = np.random.default_rng(0)
    df = pd.DataFrame({f"m{i}": rng.normal(size=100) * (i + 1) for i in range(20)})
    columns = {f"m{i}": col("numeric") for i in range(20)}
    df["revenue"] = rng.uniform(1, 2, 100)
    columns["revenue"] = col("numeric", "revenue")
    p = run(distributions_stage, df, columns)
    assert len(p["summary"]) == 12 and "revenue" in p["summary"]
    assert "m19" in p["summary"] and "m0" not in p["summary"]  # highest variance first among measures


def test_no_numeric_columns_gives_empty_payload():
    df = pd.DataFrame({"a": ["x", "y"]})
    p = run(distributions_stage, df, {"a": col("categorical")})
    assert p == {"charts": [], "summary": {}}
