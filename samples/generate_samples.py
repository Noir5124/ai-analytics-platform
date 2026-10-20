"""Generate deterministic (seed 42) sample CSVs, one per niche.

Each file has a date column, role-named columns, ~3% missing cells, a few exact duplicate
rows and a few outliers so Phase 2 cleaning has something to do.

Usage: python generate_samples.py [--out DIR]
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

SEED = 42
MISSING_RATE = 0.03
N_DUPLICATES = 6
N_OUTLIERS = 5


def _dates(rng, n, start):
    days = rng.integers(0, 540, n)
    return (pd.Timestamp(start) + pd.to_timedelta(days, unit="D")).strftime("%Y-%m-%d")


def _ids(prefix, n, width=6):
    return [f"{prefix}{i:0{width}d}" for i in range(1, n + 1)]


def _pick(rng, options, n, p=None):
    return rng.choice(options, n, p=p)


def sales_retail(rng):
    n = 1200
    qty = rng.integers(1, 12, n)
    price = rng.choice([4.99, 9.99, 14.5, 19.99, 29.0, 49.9, 79.0], n)
    discount = rng.choice([0, 0, 0, 5, 10, 15, 20], n)
    revenue = np.round(qty * price * (1 - discount / 100), 2)
    cost = np.round(revenue * rng.uniform(0.5, 0.8, n), 2)
    return pd.DataFrame({
        "order_id": _ids("ORD", n),
        "order_date": _dates(rng, n, "2024-01-01"),
        "product": _pick(rng, ["Mug", "Notebook", "Backpack", "Lamp", "Headphones", "Bottle", "Cable", "Chair"], n),
        "category": _pick(rng, ["Home", "Office", "Travel", "Electronics"], n),
        "region": _pick(rng, ["North", "South", "East", "West"], n),
        "channel": _pick(rng, ["Online", "Store", "Marketplace"], n, [0.5, 0.35, 0.15]),
        "quantity": qty,
        "price": price,
        "discount": discount,
        "revenue": revenue,
        "cost": cost,
    }), ["revenue", "cost"]


def delivery_logistics(rng):
    n = 1500
    distance = np.round(rng.gamma(4, 30, n) + 5, 1)
    promised = np.round(distance / 40 + rng.choice([6, 12, 24, 48], n), 1)
    delivery = np.round(promised * rng.normal(0.95, 0.2, n).clip(0.4, 1.8), 1)
    status = np.where(delivery > promised, "late", "on_time")
    return pd.DataFrame({
        "shipment_id": _ids("SHP", n),
        "ship_date": _dates(rng, n, "2024-03-01"),
        "region": _pick(rng, ["Metro", "Suburban", "Rural", "Coastal", "Inland"], n),
        "carrier": _pick(rng, ["FastGo", "QuickShip", "BlueFleet", "NorthLine"], n),
        "distance_km": distance,
        "sla_hours": promised,
        "delivery_hours": delivery,
        "shipping_cost": np.round(8 + distance * 0.09 + rng.normal(0, 2, n).clip(-5, 8), 2),
        "delivery_status": status,
        "delivery_rating": rng.integers(1, 6, n),
    }), ["delivery_hours", "shipping_cost"]


def hr_employee(rng):
    n = 800
    age = rng.integers(21, 63, n)
    tenure = np.round(np.clip(age - 21 - rng.integers(0, 12, n), 0, None) * rng.uniform(0.2, 0.9, n), 1)
    salary = np.round(32000 + tenure * 1500 + rng.normal(0, 6000, n).clip(-12000, 20000), 0)
    return pd.DataFrame({
        "employee_id": _ids("EMP", n, 5),
        "hire_date": _dates(rng, n, "2019-01-01"),
        "department": _pick(rng, ["Sales", "Engineering", "HR", "Finance", "Support", "Operations"], n),
        "job_role": _pick(rng, ["Analyst", "Manager", "Associate", "Lead", "Specialist"], n),
        "gender": _pick(rng, ["Female", "Male", "Non-binary"], n, [0.48, 0.49, 0.03]),
        "age": age,
        "years_at_company": tenure,
        "salary": salary,
        "performance_rating": rng.integers(1, 6, n),
        "attrition": _pick(rng, ["Yes", "No"], n, [0.16, 0.84]),
    }), ["salary", "age"]


def finance(rng):
    n = 1800
    revenue = np.round(rng.lognormal(7, 0.6, n), 2)
    expense = np.round(revenue * rng.uniform(0.4, 0.95, n), 2)
    return pd.DataFrame({
        "transaction_id": _ids("TXN", n, 7),
        "transaction_date": _dates(rng, n, "2024-01-01"),
        "category": _pick(rng, ["Subscriptions", "Consulting", "Hardware", "Licensing", "Support"], n),
        "department": _pick(rng, ["Sales", "Operations", "R&D", "Marketing"], n),
        "payment_status": _pick(rng, ["paid", "pending", "overdue"], n, [0.75, 0.15, 0.10]),
        "revenue": revenue,
        "expense": expense,
        "net_profit": np.round(revenue - expense, 2),
    }), ["revenue", "expense"]


def marketing(rng):
    n = 1000
    impressions = rng.integers(2000, 60000, n)
    clicks = (impressions * rng.uniform(0.01, 0.06, n)).astype(int)
    spend = np.round(clicks * rng.uniform(0.3, 1.6, n), 2)
    conversions = (clicks * rng.uniform(0.02, 0.12, n)).astype(int)
    return pd.DataFrame({
        "campaign_id": _ids("CMP", n, 5),
        "campaign_date": _dates(rng, n, "2024-02-01"),
        "channel": _pick(rng, ["Email", "Search", "Social", "Display", "Affiliate"], n),
        "region": _pick(rng, ["US", "UK", "DE", "FR", "IN", "BR"], n),
        "segment": _pick(rng, ["New", "Returning", "Lapsed", "VIP"], n),
        "impressions": impressions,
        "clicks": clicks,
        "conversions": conversions,
        "spend": spend,
        "revenue": np.round(conversions * rng.uniform(15, 90, n), 2),
    }), ["spend", "revenue"]


def healthcare_ops(rng):
    n = 900
    age = rng.integers(1, 95, n)
    los = np.round(np.clip(rng.gamma(2.2, 2.0, n) + age / 40, 1, None)).astype(int)
    return pd.DataFrame({
        "patient_id": _ids("PT", n, 6),
        "admission_date": _dates(rng, n, "2024-01-01"),
        "department": _pick(rng, ["Cardiology", "Orthopedics", "Neurology", "Oncology", "Emergency", "Pediatrics"], n),
        "diagnosis": _pick(rng, ["Hypertension", "Fracture", "Stroke", "Pneumonia", "Diabetes", "Asthma"], n),
        "age": age,
        "gender": _pick(rng, ["Female", "Male"], n),
        "length_of_stay": los,
        "total_charges": np.round(1200 + los * rng.uniform(900, 1800, n), 2),
        "discharge_status": _pick(rng, ["Home", "Transfer", "Rehab", "Deceased"], n, [0.78, 0.1, 0.1, 0.02]),
        "patient_satisfaction": rng.integers(1, 6, n),
    }), ["total_charges", "length_of_stay"]


def supply_chain(rng):
    n = 1400
    lead = rng.gamma(3, 2.0, n).round().astype(int) + 1
    qty = rng.integers(10, 500, n)
    price = rng.choice([3.5, 8.0, 12.9, 24.0, 55.0, 120.0], n)
    reorder = rng.integers(100, 600, n)
    inventory = rng.integers(0, 2500, n)
    return pd.DataFrame({
        "order_id": _ids("PO", n),
        "order_date": _dates(rng, n, "2024-01-01"),
        "supplier_id": _pick(rng, [f"SUP-{i:03d}" for i in range(1, 9)], n),
        "product_category": _pick(rng, ["Raw Materials", "Packaging", "Electronics", "Apparel", "Chemicals"], n),
        "warehouse": _pick(rng, ["North DC", "South DC", "East Hub", "West Hub"], n),
        "transport_mode": _pick(rng, ["Road", "Sea", "Air", "Rail"], n, [0.5, 0.25, 0.15, 0.10]),
        "quantity": qty,
        "unit_price": price,
        "revenue": np.round(qty * price, 2),
        "lead_time_days": lead,
        "inventory_level": inventory,
        "reorder_point": reorder,
        "stockout": np.where(inventory < reorder * 0.4, "Yes", "No"),
        "defect_rate": np.round(rng.gamma(2, 0.8, n), 2),
    }), ["revenue", "inventory_level"]


GENERATORS = {
    "sales_retail": sales_retail,
    "delivery_logistics": delivery_logistics,
    "hr_employee": hr_employee,
    "finance": finance,
    "marketing": marketing,
    "healthcare_ops": healthcare_ops,
    "supply_chain": supply_chain,
}


def _messy(df, rng, outlier_cols):
    df = df.copy()
    keep_clean = {c for c in df.columns if c.endswith("_id") or c.endswith("_date")}
    for col in df.columns:
        if col in keep_clean:
            continue
        mask = rng.random(len(df)) < MISSING_RATE
        if pd.api.types.is_integer_dtype(df[col]):
            df[col] = df[col].astype("float64")
        df.loc[mask, col] = np.nan
    for col in outlier_cols:
        idx = rng.choice(len(df), N_OUTLIERS, replace=False)
        df[col] = df[col].astype("float64")
        df.loc[idx, col] = df[col].max() * rng.uniform(8, 15, N_OUTLIERS)
    dup = df.iloc[rng.choice(len(df), N_DUPLICATES, replace=False)]
    return pd.concat([df, dup], ignore_index=True)


def generate(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, fn in GENERATORS.items():
        rng = np.random.default_rng(SEED)
        df, outlier_cols = fn(rng)
        df = _messy(df, rng, outlier_cols)
        df.to_csv(out_dir / f"{name}.csv", index=False, lineterminator="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parent)
    generate(parser.parse_args().out)
