import json

import numpy as np
import pandas as pd
import pytest

from app.charts import recommend as rc
from app.charts.spec import make_spec


def test_spec_rounds_and_rejects_non_finite():
    s = make_spec("a", "bar", "t", series=[], data=[{"v": 1.23456789012}], unit="count")
    assert s["data"][0]["v"] == 1.23456789
    with pytest.raises(ValueError):
        make_spec("a", "bar", "t", series=[], data=[{"v": float("nan")}])
    with pytest.raises(ValueError):
        make_spec("a", "nope", "t", series=[], data=[])


def test_time_series_one_series_is_area_many_is_line():
    one = rc.chart_for_time_series("t", "T", ["a", "b"], [("m", "M", [1, 2])])
    assert one["type"] == "area" and one["data"] == [{"x": "a", "m": 1}, {"x": "b", "m": 2}]
    many = rc.chart_for_time_series("t", "T", ["a", "b"], [("m", "M", [1, 2]), ("n", "N", [3, 4])])
    assert many["type"] == "line" and len(many["series"]) == 2
    assert rc.chart_for_time_series("t", "T", [], []) is None


def test_category_metric_up_to_12_sorted_hbar():
    spec = rc.chart_for_category_metric("c", "C", list("abcdefghijkl"), list(range(12)))
    assert spec["type"] == "hbar" and len(spec["data"]) == 12
    assert [d["value"] for d in spec["data"]] == sorted(range(12), reverse=True)


def test_category_metric_over_12_top10_plus_other():
    spec = rc.chart_for_category_metric("c", "C", [f"k{i}" for i in range(13)], list(range(13)))
    assert len(spec["data"]) == 11 and spec["data"][-1] == {"label": "Other", "value": 3}  # 0+1+2
    mean = rc.chart_for_category_metric("c", "C", [f"k{i}" for i in range(13)], [float(i) for i in range(13)],
                                        agg="mean", weights=[1.0, 3.0, 1.0] + [1.0] * 10)
    # the three groups folded into Other are 0, 1, 2 with weights 1, 3, 1
    assert mean["data"][-1] == {"label": "Other", "value": pytest.approx(1.0)}


def test_callers_other_row_merges_into_overflow_other():
    labels = [f"k{i}" for i in range(12)] + ["Other"]
    spec = rc.chart_for_category_metric("c", "C", labels, [float(i) for i in range(12)] + [100.0])
    names = [d["label"] for d in spec["data"]]
    assert names.count("Other") == 1 and len(names) == 11
    assert spec["data"][-1]["value"] == 100 + 0 + 1
    small = rc.chart_for_category_metric("c", "C", ["a", "Other", "b"], [1.0, 9.0, 2.0])
    assert [d["label"] for d in small["data"]] == ["b", "a", "Other"]  # Other stays last


def test_part_to_whole_donut_up_to_6_else_hbar():
    assert rc.chart_for_part_to_whole("p", "P", list("abcdef"), [1] * 6)["type"] == "donut"
    assert rc.chart_for_part_to_whole("p", "P", list("abcdefg"), [1] * 7)["type"] == "hbar"
    assert rc.chart_for_part_to_whole("p", "P", ["a", "b"], [5, -1])["type"] == "hbar"  # shares need non-negative


def test_distribution_is_histogram_plus_box_with_capped_bins():
    rng = np.random.default_rng(0)
    for n in (30, 100_000):
        hist, box = rc.chart_for_distribution(pd.Series(rng.normal(size=n)), "d", "D")
        assert hist["type"] == "histogram" and box["type"] == "box"
        assert 10 <= len(hist["data"]) <= 40 and sum(b["count"] for b in hist["data"]) == n
    assert rc.chart_for_distribution(pd.Series([1, 1, 1, 1]), "d", "D") == []


def test_box_whiskers_exclude_outliers():
    _, box = rc.chart_for_distribution(pd.Series(list(range(1, 21)) + [1000]), "d", "D")
    row = box["data"][0]
    assert row["outliers"] == 1 and row["max"] == 20


def test_scatter_points_capped_and_flagged():
    rng = np.random.default_rng(1)
    x = pd.Series(rng.normal(size=5000), name="x")
    spec = rc.chart_for_two_numeric(x, (x * 2 + 1).rename("y"), "s", "S")
    assert spec["type"] == "scatter" and spec["contains_points"] is True and len(spec["data"]) == 500
    fit = spec["annotations"][0]
    assert fit["type"] == "linear_fit" and fit["slope"] == pytest.approx(2, rel=1e-4) and fit["n"] == 5000
    again = rc.chart_for_two_numeric(x, (x * 2 + 1).rename("y"), "s", "S")
    assert again == spec  # seeded sampling
    assert rc.chart_for_two_numeric(x, pd.Series(np.ones(5000), name="y"), "s", "S") is None


def test_matrix_is_heatmap_skipping_nan():
    spec = rc.chart_for_matrix("m", "M", ["a", "b"], np.array([[1.0, np.nan], [0.5, 1.0]]))
    assert spec["type"] == "heatmap" and len(spec["data"]) == 3
    assert rc.chart_for_matrix("m", "M", ["a"], np.array([[np.nan]])) is None


def test_cat_cat_is_stacked_bar():
    a = pd.Series(["x", "x", "y", None])
    b = pd.Series(["p", "q", "p", "p"])
    spec = rc.chart_for_cat_cat("c", "C", a, b)
    assert spec["type"] == "stacked_bar"
    json.dumps(spec, allow_nan=False)
    assert sum(sum(v for k, v in row.items() if k != "label") for row in spec["data"]) == 4
    assert "(missing)" in [row["label"] for row in spec["data"]]
