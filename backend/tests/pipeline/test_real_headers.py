from app.pipeline.profile import profile_dataframe
from tests.conftest import read_fixture_lines, synth_frame_from_names

EXPECTED = {
    "order_date": "date", "pickup_date": "pickup_date", "delivery_date": "delivery_date",
    "expected_time_hours": "promised_time", "delivery_time_hours": "delivery_time", "order_value": "revenue",
    "fuel_cost": "cost", "delivery_cost": "cost", "late_delivery_penalty": "cost", "package_weight_kg": "weight",
    "source_latitude": "latitude", "destination_longitude": "longitude", "traffic_delay_minutes": "delay",
    "number_of_stops": "stops", "delivery_partner": "carrier", "weather_condition": "weather", "delayed": "late_flag",
    "customer_satisfaction_score": "satisfaction", "source_city": "city", "destination_city": "city",
    "carbon_emission_kg": "emissions", "vehicle_capacity_utilization": "utilization",
    "warehouse_location": "warehouse", "route_type": "route", "delivery_priority": "priority",
    "delivery_shift": "shift", "driver_experience_years": "experience", "return_requested": "return_flag",
    "holiday_season": "holiday_flag", "profit_margin": "margin", "customer_type": "segment",
    "traffic_level": "traffic", "vehicle_type": "vehicle_type",
}


def test_user_logistics_columns_coverage():
    df = synth_frame_from_names(read_fixture_lines("logistics_63_columns.txt"), rows=300, seed=1)
    cols = profile_dataframe(df, ["delivery_logistics"])["columns"]
    mapped = {c: v["role"] for c, v in cols.items() if v["role"]}
    assert len(mapped) >= 35
    assert all(v["usage"] in {"kpi_role", "measure", "dimension", "flag", "time", "excluded"} for v in cols.values())
    for col, role in EXPECTED.items():
        assert mapped.get(col) == role, col


SUPPLY_EXPECTED = {
    "inventory_level": "inventory_level", "reorder_point": "reorder_point", "stockout": "stockout_flag",
    "lead_time_days": "lead_time", "defect_rate": "defect_rate", "transport_mode": "transport_mode",
    "supplier_id": "supplier",
}


def _supply_frame():
    from app.datasets.reader import read_dataframe
    from tests.conftest import FIXTURES

    return read_dataframe((FIXTURES / "supply_chain_orders_sample.csv").read_bytes(), "csv")


def test_supply_chain_manual_dataset_headers():
    cols = profile_dataframe(_supply_frame(), ["supply_chain"])["columns"]
    mapped = {c: v["role"] for c, v in cols.items() if v["role"]}
    assert len(mapped) >= 25
    for col, role in SUPPLY_EXPECTED.items():
        assert mapped.get(col) == role, col


def test_supply_chain_with_sales_retail_still_correct():
    cols = profile_dataframe(_supply_frame(), ["supply_chain", "sales_retail"])["columns"]
    mapped = {c: v["role"] for c, v in cols.items() if v["role"]}
    assert len(mapped) >= 25
    for col, role in SUPPLY_EXPECTED.items():
        assert mapped.get(col) == role, col
