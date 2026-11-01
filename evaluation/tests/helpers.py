"""Small builders shared by the harness tests."""
from pathlib import Path

import numpy as np
import pandas as pd

from evaluation.spec import DatasetSpec

REPO = Path(__file__).resolve().parents[2]


def make_spec(**kw) -> DatasetSpec:
    base = dict(key="stub", title="Stub", source="repo", source_id="x", licence="test", niches=["sales_retail"],
                target="y", task="regression", loader=lambda cache: pd.DataFrame(), why="test")
    base.update(kw)
    return DatasetSpec(**base)


def regression_frame(n=600, seed=0, extra=None) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    a, b = rng.normal(size=n), rng.normal(size=n)
    df = pd.DataFrame({
        "price": np.round(50 + 10 * a, 2), "quantity": np.round(20 + 5 * b, 2),
        "region": rng.choice(["north", "south", "east"], n),
        "order_date": (pd.Timestamp("2024-01-01") + pd.to_timedelta(np.arange(n) % 300, unit="D")).strftime("%Y-%m-%d"),
        "customer_id": [f"C{i % 60:03d}" for i in range(n)],
        "y": 3 * a + 2 * b + rng.normal(scale=2.0, size=n),
    })
    return df.assign(**(extra or {}))
