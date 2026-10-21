import json
import uuid

import numpy as np
import pandas as pd

from app.pipeline.stages import StageContext

_USAGE = {"numeric": "measure", "categorical": "dimension", "datetime": "time"}


def col(type_, role=None, usage=None):
    return {"type": type_, "role": role, "confidence": 0.9,
            "usage": usage or ("kpi_role" if role else _USAGE.get(type_, "excluded"))}


def ctx(columns):
    return StageContext(columns=columns, niches=["sales_retail"], run_id=uuid.uuid4())


def sales_frame(n=400, seed=0, years=1.0):
    rng = np.random.default_rng(seed)
    days = int(365 * years)
    df = pd.DataFrame({
        "order_id": [f"ORD-{i:05d}" for i in range(n)],
        "day": pd.Timestamp("2024-01-01") + pd.to_timedelta(rng.integers(0, days, n), unit="D"),
        "region": rng.choice(["north", "south", "east", "west"], n),
        "channel": rng.choice(["web", "store"], n),
        "quantity": rng.integers(1, 20, n),
        "revenue": rng.uniform(10, 500, n).round(2),
        "rating": rng.uniform(1, 5, n).round(1),
    })
    df["margin_pct"] = (df["revenue"] * 0.1 + rng.normal(0, 5, n)).round(2)
    columns = {
        "order_id": col("id", "order_id"), "day": col("datetime", "date"),
        "region": col("categorical", "region"), "channel": col("categorical", "channel"),
        "quantity": col("numeric", "quantity"), "revenue": col("numeric", "revenue"),
        "rating": col("numeric", "rating"), "margin_pct": col("numeric"),
    }
    return df, columns


def run(stage, df, columns):
    res = stage(df, ctx(columns))
    json.dumps(res.payload, allow_nan=False)
    assert res.df is None and set(res.payload) == {"charts", "summary"}
    return res.payload


def by_id(payload):
    return {c["id"]: c for c in payload["charts"]}
