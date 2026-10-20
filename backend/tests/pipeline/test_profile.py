import json

import numpy as np
import pandas as pd
import pytest

from app.pipeline.profile import infer_column_type, profile_dataframe


@pytest.mark.parametrize("values,expected", [
    (["$1,200", "300", "45.5%", None], "numeric"),
    (["2024-01-03", "2024-02-11", "2024-03-09"], "datetime"),
    (["yes", "No", "YES"], "boolean"),
    (["A", "B", "A", "C"] * 10, "categorical"),
    ([None, None], "text"),
    ([1, 0, 1, 1], "boolean"),
    (["Jan 3, 2024", "Feb 11, 2024", "Mar 9 2024"], "datetime"),
])
def test_infer_types(values, expected):
    assert infer_column_type(pd.Series(values)) == expected


def test_id_column_detected():
    s = pd.Series([f"ORD-{i}" for i in range(200)], name="order_id")
    assert infer_column_type(s) == "id"


def test_unique_strings_without_id_name_are_id_only_when_many():
    assert infer_column_type(pd.Series([f"x{i}" for i in range(200)], name="notes")) == "id"
    assert infer_column_type(pd.Series(["delivered", "late"], name="notes")) == "categorical"


def test_high_cardinality_repeats_are_text():
    s = pd.Series([f"word{i % 150}" for i in range(300)], name="notes")
    assert infer_column_type(s) == "text"


def test_type_inference_emits_no_warnings(recwarn):
    infer_column_type(pd.Series(["alpha", "beta", "gamma"] * 10))
    infer_column_type(pd.Series(["03/01/2024", "2024-02-11", "Mar 9 2024"]))
    assert len(recwarn) == 0


def test_profile_shape_and_json_serialisable():
    df = pd.DataFrame({
        "Order Date": pd.to_datetime(["2024-01-01", "2024-01-02", None]),
        "Revenue": np.array([10, 20, 30], dtype=np.int64),
        "Region": ["N", None, "S"],
        "Score": [1.5, np.nan, 2.5],
    })
    profile = profile_dataframe(df, "sales_retail")
    json.dumps(profile)  # plain Python types only
    assert profile["row_count"] == 3 and profile["col_count"] == 4
    rev = profile["columns"]["Revenue"]
    assert rev["type"] == "numeric" and rev["role"] == "revenue" and rev["missing_pct"] == 0.0
    assert profile["columns"]["Region"]["missing_pct"] == 33.33
    assert profile["columns"]["Region"]["sample_values"] == ["N", "S"]
    assert profile["columns"]["Order Date"]["role"] == "date"
    assert profile["capabilities"]["has_datetime"] and not profile["capabilities"]["min_rows_for_ml"]


def test_sample_values_capped_at_five():
    df = pd.DataFrame({"x": [f"v{i}" for i in range(30)]})
    assert len(profile_dataframe(df, "other")["columns"]["x"]["sample_values"]) == 5
