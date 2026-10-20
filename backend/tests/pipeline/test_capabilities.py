from app.pipeline.capabilities import compute_capabilities


def test_capabilities_small_dataset():
    caps = compute_capabilities({"d": {"type": "datetime", "role": "date", "unique_count": 10}}, row_count=50)
    assert caps["has_datetime"] and not caps["min_rows_for_ml"]
    assert not caps["has_numeric_target"] and not caps["has_segments"]


def test_capabilities_categorical_bounds():
    cols = {
        "a": {"type": "categorical", "role": None, "unique_count": 30},
        "b": {"type": "numeric", "role": None, "unique_count": 80},
    }
    caps = compute_capabilities(cols, row_count=100)
    assert caps["has_segments"] and not caps["has_categorical_target"]
    assert caps["has_numeric_target"] and caps["min_rows_for_ml"]

    cols["a"]["unique_count"] = 1
    caps = compute_capabilities(cols, row_count=99)
    assert not caps["has_segments"] and not caps["has_categorical_target"] and not caps["min_rows_for_ml"]
