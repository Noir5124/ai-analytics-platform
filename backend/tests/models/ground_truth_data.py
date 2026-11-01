"""Seeded synthetic datasets whose true drivers, directions, leaks and totals are known, so tests can check that what the
app claims (drivers, directions, KPIs, ranges, forecasts) matches the truth. Every generator returns (frame, truth)."""
import calendar

import numpy as np
import pandas as pd

from app.kpis.timeaxis import FREQ


def make_linear(n: int = 1500, seed: int = 0):
    """y = 3a + 2b + noise; four unrelated numeric columns."""
    rng = np.random.default_rng(seed)
    df = pd.DataFrame({"a": rng.normal(size=n), "b": rng.normal(size=n)})
    for i in range(1, 5):
        df[f"n{i}"] = rng.normal(size=n)
    df["y"] = 3 * df["a"] + 2 * df["b"] + rng.normal(scale=1.0, size=n)
    return df, {"target": "y", "drivers": ["a", "b"], "signs": {"a": 1, "b": 1},
                "noise": [f"n{i}" for i in range(1, 5)], "coefficients": {"a": 3.0, "b": 2.0}}


def make_threshold(n: int = 1500, seed: int = 0):
    """y jumps by 10 when c > 0.5; segment 'gold' adds 3 and 'silver' removes 3; three unrelated columns."""
    rng = np.random.default_rng(seed)
    df = pd.DataFrame({"c": rng.uniform(size=n), "seg": rng.choice(["gold", "silver", "bronze", "tin"], n)})
    for i in range(1, 4):
        df[f"z{i}"] = rng.normal(size=n)
    effect = df["seg"].map({"gold": 3.0, "silver": -3.0, "bronze": 0.0, "tin": 0.0})
    df["y"] = 10.0 * (df["c"] > 0.5) + effect + rng.normal(scale=1.0, size=n)
    return df, {"target": "y", "drivers": ["c", "seg"], "noise": [f"z{i}" for i in range(1, 4)], "threshold": 0.5}


def make_noise_target(n: int = 1000, seed: int = 0):
    """Target independent of every input."""
    rng = np.random.default_rng(seed)
    df = pd.DataFrame({f"x{i}": rng.normal(size=n) for i in range(1, 6)})
    df["grp"] = rng.choice(["p", "q", "r"], n)
    df["y"] = rng.normal(size=n)
    return df, {"target": "y", "drivers": [], "noise": [f"x{i}" for i in range(1, 6)] + ["grp"]}


def make_leaky(n: int = 1500, seed: int = 0):
    """y = a * b exactly. `copy_of_y` is y plus tiny noise (an obvious leak); a and b together calculate y."""
    rng = np.random.default_rng(seed)
    df = pd.DataFrame({"a": rng.uniform(1, 10, n), "b": rng.uniform(1, 10, n)})
    df["w1"], df["w2"] = rng.normal(size=n), rng.normal(size=n)
    df["y"] = df["a"] * df["b"]
    df["copy_of_y"] = df["y"] + rng.normal(scale=0.01 * df["y"].std(), size=n)
    return df, {"target": "y", "leak_copy": "copy_of_y", "product_factors": ["a", "b"], "noise": ["w1", "w2"]}


def make_classification(n: int = 2000, seed: int = 0):
    """Binary churn (about 12% yes): shorter tenure and the basic plan raise the risk; two unrelated columns."""
    rng = np.random.default_rng(seed)
    df = pd.DataFrame({"tenure": rng.integers(1, 73, n), "plan": rng.choice(["basic", "standard", "premium"], n)})
    df["m1"], df["m2"] = rng.normal(size=n), rng.normal(size=n)
    logit = -0.07 * (df["tenure"] - 36) + df["plan"].map({"basic": 1.0, "standard": 0.0, "premium": -1.0}) - 2.6
    df["churn"] = np.where(rng.uniform(size=n) < 1 / (1 + np.exp(-logit)), "yes", "no")
    return df, {"target": "churn", "drivers": ["tenure", "plan"], "signs": {"tenure": -1}, "noise": ["m1", "m2"],
                "positive": "yes", "yes_share": float((df["churn"] == "yes").mean())}


REGIONS = {"north": 40, "south": 25, "east": 20, "west": 15}  # orders per 100 in every month
CATEGORIES = {"Tools": 20.0, "Garden": 35.0, "Toys": 12.5, "Books": 8.0}
MONTHS = 24
GROWTH = 1.02


def make_sales(n: int = 2400, seed: int = 0):
    """24 months x 100 orders (n is fixed by that design). Every month has the same mix of regions, categories and
    quantities, and prices rise 2% per month, so monthly revenue grows exactly 2% per month and 'north' is the top region."""
    rng = np.random.default_rng(seed)
    template = pd.DataFrame({
        "region": np.repeat(list(REGIONS), list(REGIONS.values())),
        "product_category": np.tile(list(CATEGORIES), 25),
        "quantity": np.tile([1, 2, 3, 4, 5], 20),
    })
    template = template.sample(frac=1, random_state=seed).reset_index(drop=True)
    frames = []
    for m in range(MONTHS):
        month = pd.Period("2023-01", "M") + m
        part = template.copy()
        days = calendar.monthrange(month.year, month.month)[1]
        part["order_date"] = [f"{month.year}-{month.month:02d}-{(i % days) + 1:02d}" for i in range(len(part))]
        part["price"] = (part["product_category"].map(CATEGORIES) * GROWTH**m).round(2)
        frames.append(part)
    df = pd.concat(frames, ignore_index=True)
    df["revenue"] = (df["price"] * df["quantity"]).round(2)
    df["order_id"] = [f"O{i:05d}" for i in rng.permutation(len(df))]
    df = df[["order_id", "order_date", "region", "product_category", "price", "quantity", "revenue"]]
    by_region = df.groupby("region")["revenue"].sum()
    return df, {"total_revenue": float(df["revenue"].sum()), "orders": int(df["order_id"].nunique()),
                "avg_order_value": float(df["revenue"].sum() / df["order_id"].nunique()),
                "units": int(df["quantity"].sum()), "revenue_by_region": by_region.to_dict(),
                "top_region": str(by_region.idxmax()), "trend": "up", "monthly_growth": GROWTH - 1,
                "last_month": "2024-12", "previous_month": "2024-11"}


def make_seasonal_series(seed: int = 0, weeks: int = 156):
    """A weekly series with a clear yearly cycle (period 52) and a mild trend: [{label, value}], oldest first."""
    rng = np.random.default_rng(seed)
    idx = pd.period_range("2021-01-04", periods=weeks, freq=FREQ["week"])
    values = [500 + 0.5 * i + 120 * np.sin(2 * np.pi * i / 52) + rng.normal(0, 8) for i in range(weeks)]
    periods = [{"label": p.start_time.strftime("%Y-%m-%d"), "value": float(v)} for p, v in zip(idx, values)]
    return periods, {"granularity": "week", "season": 52}
