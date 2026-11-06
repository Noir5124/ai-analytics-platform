"""Generate a clean, realistic India-only supply-chain dataset (amounts in INR) that maps fully onto the app's
Supply Chain / Inventory and Sales / Retail KPI roles.

Usage: python test-data/generate_india_supply_chain.py  -> writes test-data/india_supply_chain_orders.csv

Design notes (so results are explainable in a demo):
- 15,000 orders from 2024-01-01 to 2026-10-31 (34 complete months), with a Diwali/festive peak in Oct-Nov and
  monsoon delays in Jun-Sep.
- freight_charge depends on distance, weight, transport mode and priority; delivery time depends on distance, mode,
  carrier and monsoon; late_delivery = delivered after the promised days; stockouts follow low inventory vs reorder point.
- Column names match the app's role synonyms; there is exactly one cost column (cogs) so gross profit is not ambiguous.
- Light realism only: ~1% missing values in two numeric columns, no deliberate format mess.
"""
from pathlib import Path

import numpy as np
import pandas as pd

RNG = np.random.default_rng(42)
N = 15_000

WAREHOUSES = {  # city: (state, region)
    "Mumbai": ("Maharashtra", "West"), "Pune": ("Maharashtra", "West"), "Ahmedabad": ("Gujarat", "West"),
    "Delhi": ("Delhi", "North"), "Gurugram": ("Haryana", "North"), "Lucknow": ("Uttar Pradesh", "North"),
    "Bengaluru": ("Karnataka", "South"), "Chennai": ("Tamil Nadu", "South"), "Hyderabad": ("Telangana", "South"),
    "Kolkata": ("West Bengal", "East"), "Bhubaneswar": ("Odisha", "East"), "Nagpur": ("Maharashtra", "Central"),
}
CITIES = ["Mumbai", "Delhi", "Bengaluru", "Chennai", "Hyderabad", "Kolkata", "Pune", "Ahmedabad", "Jaipur", "Lucknow",
          "Kochi", "Indore", "Bhopal", "Patna", "Guwahati", "Chandigarh", "Coimbatore", "Visakhapatnam", "Surat", "Nagpur"]
COORD = {  # approximate (lat, lon) for distance
    "Mumbai": (19.08, 72.88), "Pune": (18.52, 73.86), "Ahmedabad": (23.02, 72.57), "Delhi": (28.61, 77.21),
    "Gurugram": (28.46, 77.03), "Lucknow": (26.85, 80.95), "Bengaluru": (12.97, 77.59), "Chennai": (13.08, 80.27),
    "Hyderabad": (17.39, 78.49), "Kolkata": (22.57, 88.36), "Bhubaneswar": (20.30, 85.82), "Nagpur": (21.15, 79.09),
    "Jaipur": (26.91, 75.79), "Kochi": (9.93, 76.27), "Indore": (22.72, 75.86), "Bhopal": (23.26, 77.41),
    "Patna": (25.59, 85.14), "Guwahati": (26.14, 91.74), "Chandigarh": (30.73, 76.78), "Coimbatore": (11.02, 76.96),
    "Visakhapatnam": (17.69, 83.22), "Surat": (21.17, 72.83),
}
CATEGORIES = {  # category: (unit price range INR, weight range kg, margin range)
    "Electronics": ((2_500, 85_000), (0.3, 8), (0.10, 0.22)),
    "Home Appliances": ((3_000, 60_000), (4, 45), (0.12, 0.25)),
    "Apparel": ((299, 4_999), (0.2, 2), (0.35, 0.60)),
    "FMCG": ((49, 1_499), (0.2, 6), (0.08, 0.18)),
    "Pharmaceuticals": ((80, 6_000), (0.1, 3), (0.20, 0.40)),
    "Auto Parts": ((450, 25_000), (0.5, 30), (0.15, 0.30)),
    "Furniture": ((4_000, 75_000), (10, 80), (0.18, 0.35)),
    "Agri Inputs": ((300, 8_000), (5, 50), (0.10, 0.20)),
}
CARRIERS = {"Delhivery": 1.00, "Blue Dart": 0.85, "DTDC": 1.10, "Ecom Express": 1.05, "India Post": 1.35, "Gati": 1.15}
MODES = {"Road": (1.0, 1.0), "Rail": (0.7, 1.3), "Air": (3.2, 0.35), "Sea": (0.5, 2.2)}  # (cost factor, time factor)


def haversine(a: str, b: str) -> float:
    (la1, lo1), (la2, lo2) = COORD[a], COORD[b]
    la1, lo1, la2, lo2 = map(np.radians, (la1, lo1, la2, lo2))
    h = np.sin((la2 - la1) / 2) ** 2 + np.cos(la1) * np.cos(la2) * np.sin((lo2 - lo1) / 2) ** 2
    return float(6371 * 2 * np.arcsin(np.sqrt(h)))


# order dates with a festive peak (Oct-Nov) and a mild dip in the monsoon
days = pd.date_range("2024-01-01", "2026-10-31", freq="D")
weight = np.ones(len(days))
weight[days.month.isin([10, 11])] *= 1.6
weight[days.month.isin([3])] *= 1.15            # financial year-end push
weight[days.month.isin([7, 8])] *= 0.85
weight *= 1 + 0.18 * (days.year - 2024)         # business growth
order_date = pd.Series(pd.to_datetime(RNG.choice(days, N, p=weight / weight.sum()))).sort_values().reset_index(drop=True)

wh = RNG.choice(list(WAREHOUSES), N)
dest = RNG.choice(CITIES, N)
same = dest == wh
dest[same] = RNG.choice(CITIES, same.sum())
road_km = np.array([max(15.0, haversine(w, d) * RNG.uniform(1.15, 1.35)) if w != d else RNG.uniform(15, 60)
                    for w, d in zip(wh, dest)])

cat = RNG.choice(list(CATEGORIES), N, p=[0.16, 0.10, 0.18, 0.20, 0.10, 0.10, 0.06, 0.10])
lo_hi = np.array([CATEGORIES[c][0] for c in cat], dtype=float)
unit_price = np.round(np.exp(RNG.uniform(np.log(lo_hi[:, 0]), np.log(lo_hi[:, 1]))), 2)
qty = np.where(np.isin(cat, ["FMCG", "Apparel", "Pharmaceuticals"]), RNG.integers(5, 200, N), RNG.integers(1, 25, N))
margin = np.array([RNG.uniform(*CATEGORIES[c][2]) for c in cat])
discount_pct = np.round(np.clip(RNG.choice([0, 5, 10, 15, 20, 25], N, p=[.35, .2, .2, .12, .08, .05])
                                + np.where(order_date.dt.month.isin([10, 11]), 5, 0), 0, 40), 1)
revenue = np.round(unit_price * qty * (1 - discount_pct / 100), 2)
cogs = np.round(unit_price * qty * (1 - margin), 2)

w_lo_hi = np.array([CATEGORIES[c][1] for c in cat], dtype=float)
package_weight_kg = np.round(RNG.uniform(w_lo_hi[:, 0], w_lo_hi[:, 1]) * np.sqrt(qty), 2)

mode = np.where(road_km > 1500, RNG.choice(list(MODES), N, p=[.45, .30, .20, .05]),
                RNG.choice(["Road", "Rail", "Air"], N, p=[.80, .12, .08]))
priority = RNG.choice(["Standard", "Express", "Same Day"], N, p=[.70, .25, .05])
priority[(priority == "Same Day") & (road_km > 400)] = "Express"
carrier = RNG.choice(list(CARRIERS), N, p=[.28, .18, .18, .14, .12, .10])
mode_cost = np.array([MODES[m][0] for m in mode])
mode_time = np.array([MODES[m][1] for m in mode])
prio_cost = np.select([priority == "Express", priority == "Same Day"], [1.45, 2.2], 1.0)
freight_charge = np.round((60 + 0.9 * road_km ** 0.85 + 11 * package_weight_kg ** 0.9) * mode_cost * prio_cost
                          * RNG.lognormal(0, 0.12, N), 2)
carbon_emission_kg = np.round(road_km * package_weight_kg / 1000 * np.select(
    [mode == "Air", mode == "Rail", mode == "Sea"], [0.60, 0.03, 0.015], 0.11) * RNG.uniform(0.9, 1.1, N), 3)

monsoon = order_date.dt.month.isin([6, 7, 8, 9]).to_numpy()
festive = order_date.dt.month.isin([10, 11]).to_numpy()
carrier_time = np.array([CARRIERS[c] for c in carrier])
expected_delivery_days = np.clip(np.ceil(1 + road_km / 450 * mode_time
                                         * np.select([priority == "Express", priority == "Same Day"], [0.6, 0.2], 1.0)),
                                 1, 15).astype(int)
transit = (0.6 + road_km / 450 * mode_time) * carrier_time \
    * np.select([priority == "Express", priority == "Same Day"], [0.65, 0.25], 1.0) \
    * (1 + 0.28 * monsoon + 0.12 * festive) * RNG.lognormal(0, 0.18, N)
delivery_time_days = np.clip(np.round(transit), 0, 30).astype(int)
late_delivery = np.where(delivery_time_days > expected_delivery_days, "Yes", "No")

ship_lag = RNG.integers(0, 3, N)
ship_date = order_date + pd.to_timedelta(ship_lag, unit="D")
delivery_date = ship_date + pd.to_timedelta(delivery_time_days, unit="D")

supplier_id = RNG.choice([f"SUP-{i:03d}" for i in range(1, 61)], N)
supplier_quality = {s: RNG.uniform(0.3, 4.5) for s in np.unique(supplier_id)}
defect_rate = np.round(np.clip([RNG.gamma(2, supplier_quality[s] / 2) for s in supplier_id], 0, 15), 2)
supplier_rating = np.round(np.clip(5.2 - np.array([supplier_quality[s] for s in supplier_id]) * 0.6
                                   + RNG.normal(0, 0.25, N), 1, 5), 1)
lead_time_days = np.clip(np.round(RNG.gamma(4, 1.6, N) + 2 * monsoon + np.where(np.isin(cat, ["Electronics",
                         "Auto Parts"]), 3, 0)), 1, 45).astype(int)
reorder_point = RNG.integers(80, 600, N)
inventory_level = np.clip(np.round(reorder_point * RNG.lognormal(0.55, 0.45, N)
                                   * np.where(festive, 0.8, 1.0)), 0, None).astype(int)
stockout_p = np.clip(0.01 + 0.18 * (inventory_level < reorder_point * 0.6), 0, 1)
stockout = np.where(RNG.random(N) < stockout_p, "Yes", "No")
backorder_qty = np.where(stockout == "Yes", RNG.integers(1, 60, N), 0)
return_requested = np.where(RNG.random(N) < 0.03 + 0.012 * defect_rate + 0.02 * (late_delivery == "Yes"), "Yes", "No")
order_status = np.where(return_requested == "Yes", "Returned", "Delivered")
customer_id = RNG.choice([f"CUST-{i:05d}" for i in range(1, 4_001)], N)
segment = RNG.choice(["Retail", "Distributor", "Enterprise", "D2C"], N, p=[.40, .25, .15, .20])

df = pd.DataFrame({
    "order_id": [f"ORD-{i:06d}" for i in range(1, N + 1)],
    "order_date": order_date.dt.strftime("%Y-%m-%d"),
    "ship_date": ship_date.dt.strftime("%Y-%m-%d"),
    "delivery_date": delivery_date.dt.strftime("%Y-%m-%d"),
    "customer_id": customer_id,
    "customer_segment": segment,
    "supplier_id": supplier_id,
    "product_id": [f"PRD-{RNG.integers(1, 900):04d}" for _ in range(N)],
    "product_category": cat,
    "warehouse_location": wh,
    "warehouse_state": [WAREHOUSES[w][0] for w in wh],
    "region": [WAREHOUSES[w][1] for w in wh],
    "destination_city": dest,
    "carrier": carrier,
    "transport_mode": mode,
    "priority": priority,
    "quantity": qty,
    "unit_price": unit_price,
    "discount_pct": discount_pct,
    "revenue": revenue,
    "cogs": cogs,
    "freight_charge": freight_charge,
    "distance_km": np.round(road_km, 1),
    "package_weight_kg": package_weight_kg,
    "carbon_emission_kg": carbon_emission_kg,
    "lead_time_days": lead_time_days,
    "expected_delivery_days": expected_delivery_days,
    "delivery_time_days": delivery_time_days,
    "inventory_level": inventory_level,
    "reorder_point": reorder_point,
    "stockout": stockout,
    "backorder_qty": backorder_qty,
    "defect_rate": defect_rate,
    "supplier_rating": supplier_rating,
    "late_delivery": late_delivery,
    "return_requested": return_requested,
    "order_status": order_status,
})
for col, share in (("supplier_rating", 0.01), ("carbon_emission_kg", 0.008)):  # light, realistic gaps
    df.loc[RNG.random(N) < share, col] = np.nan

out = Path(__file__).with_name("india_supply_chain_orders.csv")
df.to_csv(out, index=False)
print(f"wrote {out} ({len(df):,} rows x {df.shape[1]} columns)")
