"""Generate a realistic, deliberately messy supply-chain dataset for manual testing.

Usage: python test-data/generate_supply_chain.py  -> writes test-data/supply_chain_orders.csv
"""
from pathlib import Path

import numpy as np
import pandas as pd

RNG = np.random.default_rng(7)
N = 5000
OUT = Path(__file__).with_name("supply_chain_orders.csv")

suppliers = {f"SUP-{i:03d}": name for i, name in enumerate(
    ["Apex Components", "Bluewater Textiles", "Crescent Foods", "Delta Metals", "Evergreen Packaging",
     "Falcon Electronics", "Granite Chemicals", "Harbor Plastics", "Indus Agro", "Jade Logistics Parts"], 1)}
categories = {"Electronics": (40, 900), "Apparel": (8, 120), "Groceries": (2, 40), "Raw Materials": (15, 300),
              "Packaging": (1, 25), "Chemicals": (20, 400)}
warehouses = {"Karachi DC": ("Pakistan", "South"), "Lahore DC": ("Pakistan", "North"), "Dubai Hub": ("UAE", "Gulf"),
              "Shenzhen Hub": ("China", "East Asia"), "Rotterdam Hub": ("Netherlands", "Europe")}
cities = ["Karachi", "Lahore", "Islamabad", "Dubai", "Abu Dhabi", "Shenzhen", "Guangzhou", "Rotterdam", "Hamburg", "Riyadh"]
carriers = ["DHL", "Maersk", "TCS", "Leopards", "FedEx", "Aramex"]
modes = ["Road", "Sea", "Air", "Rail"]
segments = ["Retail", "Wholesale", "Distributor", "E-commerce"]
priorities = ["Low", "Medium", "High", "Critical"]

order_date = pd.Timestamp("2024-01-01") + pd.to_timedelta(RNG.integers(0, 640, N), unit="D")
lead_time = RNG.gamma(3, 2.2, N).round().astype(int) + 1
ship_date = order_date + pd.to_timedelta(lead_time, unit="D")
mode = RNG.choice(modes, N, p=[0.5, 0.25, 0.15, 0.10])
transit_base = pd.Series(mode).map({"Road": 3, "Sea": 18, "Air": 2, "Rail": 7}).to_numpy()
transit = (transit_base + RNG.normal(0, 1.5, N)).clip(1).round().astype(int)
promised = transit_base + 2
delivery_date = ship_date + pd.to_timedelta(transit, unit="D")

cat = RNG.choice(list(categories), N)
lo = np.array([categories[c][0] for c in cat]); hi = np.array([categories[c][1] for c in cat])
unit_price = (lo + RNG.random(N) * (hi - lo)).round(2)
unit_cost = (unit_price * RNG.uniform(0.55, 0.85, N)).round(2)
qty = RNG.integers(5, 400, N)
revenue = (unit_price * qty).round(2)
wh = RNG.choice(list(warehouses), N)
distance = (transit * RNG.uniform(120, 420, N)).round(1)
weight = (qty * RNG.uniform(0.1, 3.5, N)).round(1)
shipping_cost = (distance * 0.08 + weight * 0.35 + RNG.normal(0, 10, N)).clip(5).round(2)
inventory = RNG.integers(0, 2500, N)
reorder_point = RNG.integers(150, 600, N)
status = np.where(transit > promised, "Delayed", "Delivered")
status[RNG.random(N) < 0.05] = "In Transit"
status[RNG.random(N) < 0.03] = "Cancelled"

df = pd.DataFrame({
    "order_id": [f"PO-{100000 + i}" for i in range(N)],
    "order_date": order_date.strftime("%Y-%m-%d"),
    "ship_date": ship_date.strftime("%Y-%m-%d"),
    "delivery_date": delivery_date.strftime("%Y-%m-%d"),
    "supplier_id": RNG.choice(list(suppliers), N),
    "product_id": [f"SKU-{x:05d}" for x in RNG.integers(1, 1800, N)],
    "product_category": cat,
    "warehouse_location": wh,
    "country": [warehouses[w][0] for w in wh],
    "region": [warehouses[w][1] for w in wh],
    "destination_city": RNG.choice(cities, N),
    "customer_segment": RNG.choice(segments, N),
    "carrier": RNG.choice(carriers, N),
    "transport_mode": mode,
    "priority": RNG.choice(priorities, N, p=[0.3, 0.4, 0.22, 0.08]),
    "quantity": qty,
    "unit_price": unit_price.astype(object),
    "unit_cost": unit_cost,
    "revenue": revenue.astype(object),
    "shipping_cost": shipping_cost,
    "lead_time_days": lead_time,
    "expected_delivery_days": promised,
    "delivery_time_days": transit,
    "distance_km": distance,
    "package_weight_kg": weight,
    "carbon_emission_kg": (distance * weight / 1000 * pd.Series(mode).map({"Road": 0.1, "Sea": 0.015, "Air": 0.6, "Rail": 0.03}).to_numpy()).round(2),
    "inventory_level": inventory,
    "reorder_point": reorder_point,
    "stockout": np.where(inventory < reorder_point * 0.3, "Yes", "No"),
    "late_delivery": np.where(transit > promised, "yes", "no"),
    "return_requested": np.where(RNG.random(N) < 0.06, "Y", "N"),
    "defect_rate": (RNG.beta(1.2, 40, N) * 100).round(2).astype(object),
    "supplier_rating": RNG.choice([1, 2, 3, 4, 5], N, p=[0.03, 0.07, 0.2, 0.4, 0.3]),
    "order_status": status,
})

# ---- deliberate mess -------------------------------------------------------
def pick(frac): return RNG.random(N) < frac

# currency / percent strings
m = pick(0.15); df.loc[m, "unit_price"] = df.loc[m, "unit_price"].map(lambda v: f"${v:,.2f}")
m = pick(0.10); df.loc[m, "revenue"] = df.loc[m, "revenue"].map(lambda v: f"${v:,.2f}")
m = pick(0.20); df.loc[m, "defect_rate"] = df.loc[m, "defect_rate"].map(lambda v: f"{v}%")
# mixed date formats in ship_date
m = pick(0.25); df.loc[m, "ship_date"] = pd.to_datetime(df.loc[m, "ship_date"]).dt.strftime("%d/%m/%Y")
# inconsistent category spellings / whitespace
m = pick(0.06); df.loc[m, "order_status"] = df.loc[m, "order_status"].str.lower()
m = pick(0.04); df.loc[m, "order_status"] = " " + df.loc[m, "order_status"] + " "
m = pick(0.05); df.loc[m, "carrier"] = df.loc[m, "carrier"].str.upper()
m = pick(0.03); df.loc[m, "transport_mode"] = df.loc[m, "transport_mode"].str.lower()
# missing values at different rates (<5%, 5-40%, >40%)
df.loc[pick(0.02), "shipping_cost"] = np.nan
df.loc[pick(0.03), "carrier"] = np.nan
df.loc[pick(0.12), "package_weight_kg"] = np.nan
df.loc[pick(0.18), "supplier_rating"] = np.nan
df.loc[pick(0.04), "delivery_date"] = np.nan
df["discount_pct"] = np.where(RNG.random(N) < 0.45, np.nan, RNG.choice([0, 5, 10, 15], N))
df.loc[pick(0.02), "customer_segment"] = ""
# outliers and a few invalid values
df.loc[RNG.choice(N, 12, replace=False), "quantity"] = RNG.integers(5000, 20000, 12)
df.loc[RNG.choice(N, 8, replace=False), "shipping_cost"] = RNG.uniform(5000, 15000, 8).round(2)
df.loc[RNG.choice(N, 5, replace=False), "unit_cost"] = -df["unit_cost"].iloc[:5].to_numpy()
df.loc[RNG.choice(N, 3, replace=False), "order_date"] = "2031-05-01"   # future date
# exact duplicate rows
df = pd.concat([df, df.sample(40, random_state=7)], ignore_index=True).sample(frac=1, random_state=7)

df.to_csv(OUT, index=False)
print(f"wrote {OUT} — {len(df)} rows x {df.shape[1]} columns")
