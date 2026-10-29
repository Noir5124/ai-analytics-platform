import pytest

from app.chat.verify import collect_values, extract_numbers, verify


@pytest.mark.parametrize("text,tool", [
    ("Revenue was 1,234.5 last month", 1234.46),
    ("Growth of 12%", 0.1203),
    ("Up 12.3 points", 12.27),
    ("About 1.2M in sales", 1_180_000),
    ("Total $4,500", 4500),
    ("Orders were down 5% overall", -5.0),
    ("Costs fell −3.5 points", -3.52),
    ("Revenue reached 1.2 million", 1_180_000),
])
def test_formatted_numbers_verify(text, tool):
    result = verify(text, [{"value": tool}])
    assert result["checked"] == 1 and result["unverified"] == []


@pytest.mark.parametrize(
    "text", ["top 3 regions", "in 2024", "Q3 was strong", "p95 latency", "x2 and 7 items", "the 3rd region"]
)
def test_trivial_numbers_not_checked(text):
    assert verify(text, [{"value": 999}]) == {"checked": 0, "unverified": []}


def test_derived_number_is_unverified():
    result = verify("a gap of 17.5", [{"a": 40, "b": 22.5}])
    assert result == {"checked": 1, "unverified": ["17.5"]}


def test_numbers_inside_string_values_count():
    results = [{"label": "Sep 2024", "insight": "Revenue rose 12.5% vs Aug", "n": "about 1,500 orders"}]
    assert verify("Revenue rose 12.5% and 1,500 orders in 2024", results) == {"checked": 2, "unverified": []}
    assert 2024.0 in collect_values(results)


def test_collect_values_walks_depth_and_skips_bool():
    values = collect_values([{"a": [1, {"b": 2.5}], "c": True}, [3]])
    assert sorted(values) == [1.0, 2.5, 3.0]


def test_cite_markers_are_ignored():
    assert extract_numbers("Rate [kpi:on_time_rate_30] and [chart:sales_by_region_2]") == []


def test_extract_fields():
    n = extract_numbers("up −1,200.50 or 12% or 2.5k")
    assert [(x.value, x.decimals, x.percent, x.scale) for x in n] == [
        (-1200.5, 2, False, 1.0), (12.0, 0, True, 1.0), (2.5, 1, False, 1e3)
    ]


def test_tolerance_is_rounding_only():
    assert verify("12.3 points", [{"v": 12.4}])["unverified"] == ["12.3"]


def test_digits_in_iso_dates_and_day_counts_are_skipped():
    assert verify("Shipped on 2024-09-15, a 30-day window with 45-day terms.", [{"x": 1}])["unverified"] == []
    assert verify("Orders rose 45 in the 30-day window.", [{"x": 1}])["unverified"] == ["45"]
