import pytest

from app.pipeline.parsing import normalize_name


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("OrderDate", "order_date"),
        ("TotalRevenue", "total_revenue"),
        ("customerID", "customer_id"),
        ("SLA Hours", "sla_hours"),
        ("Order Date", "order_date"),
        ("  unit-price ", "unit_price"),
        ("HTTPCode", "http_code"),
    ],
)
def test_normalize_name(raw, expected):
    assert normalize_name(raw) == expected
