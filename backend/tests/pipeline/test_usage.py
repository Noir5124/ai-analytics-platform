import pytest

from app.pipeline.usage import column_usage


@pytest.mark.parametrize("type_,role,usage", [
    ("numeric", None, "measure"), ("categorical", None, "dimension"), ("boolean", None, "flag"),
    ("datetime", None, "time"), ("id", None, "excluded"), ("text", None, "excluded"),
    ("numeric", "cost", "kpi_role"), ("id", "order_id", "kpi_role"),
])
def test_column_usage(type_, role, usage):
    assert column_usage(type_, role) == usage
