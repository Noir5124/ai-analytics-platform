import json
import time
import uuid

import numpy as np
import pandas as pd
import pytest

from app.pipeline.clean import clean_dataframe, cleaning_stage
from app.pipeline.stages import StageContext


def col(type_, role=None):
    usage = {"numeric": "measure", "categorical": "dimension", "boolean": "flag", "datetime": "time"}.get(type_, "excluded")
    return {"type": type_, "role": role, "usage": "kpi_role" if role else usage}


def clean_unique(df, columns):
    """clean_dataframe on a frame made duplicate-proof by an id column, for tests not about duplicates."""
    return clean_dataframe(df.assign(_rid=range(len(df))), {**columns, "_rid": col("id")})


def actions_for(actions, name, column=None):
    return [a for a in actions if a["action"] == name and (column is None or a["column"] == column)]


def test_trims_and_normalizes_categories():
    df = pd.DataFrame({"status": [" Delivered", "delivered", "Delivered", "LATE "]})
    out, actions = clean_unique(df, {"status": col("categorical", "status")})
    assert list(out["status"]) == ["Delivered", "Delivered", "Delivered", "LATE"]
    assert actions_for(actions, "trim_whitespace", "status")[0]["rows_affected"] == 2
    assert actions_for(actions, "normalize_categories", "status")[0]["rows_affected"] == 1


def test_coerces_currency_and_percent():
    df = pd.DataFrame({"price": ["$1,200", "10", "7.5"], "rate": ["45%", "10%", "5%"]})
    out, actions = clean_unique(df, {"price": col("numeric"), "rate": col("numeric")})
    assert out["price"].tolist() == [1200.0, 10.0, 7.5]
    assert out["rate"].tolist() == [45.0, 10.0, 5.0]
    assert actions_for(actions, "coerce_type", "price")[0]["rows_affected"] == 1
    assert actions_for(actions, "coerce_type", "rate")[0]["rows_affected"] == 3


def test_drops_exact_duplicates():
    df = pd.DataFrame({"a": [1, 1, 2], "b": ["x", "x", "y"]})
    out, actions = clean_dataframe(df, {"a": col("numeric"), "b": col("categorical")})
    assert len(out) == 2
    assert actions_for(actions, "drop_duplicates")[0]["rows_affected"] == 1


@pytest.mark.parametrize(
    "missing_pct,expected",
    [(0.02, ["impute_median"]), (0.20, ["impute_median", "add_missing_flag"]), (0.50, ["drop_column"])],
)
def test_missing_value_thresholds(missing_pct, expected):
    n = 100
    values = np.arange(n, dtype=float)
    values[: int(n * missing_pct)] = np.nan
    df = pd.DataFrame({"v": values})
    out, actions = clean_unique(df, {"v": col("numeric")})
    names = [a["action"] for a in actions if a["column"] == "v" and a["action"] in
             ("impute_median", "add_missing_flag", "drop_column")]
    assert names == expected
    if expected == ["drop_column"]:
        assert "v" not in out.columns
    else:
        assert out["v"].notna().all()
        assert ("v_was_missing" in out.columns) == ("add_missing_flag" in expected)
        if "v_was_missing" in out.columns:
            assert int(out["v_was_missing"].sum()) == int(n * missing_pct)


def test_missing_threshold_boundaries():
    # exactly 5% -> flagged band, exactly 40% -> still kept, >40% dropped
    five = pd.DataFrame({"v": [np.nan] * 5 + list(range(95))})
    _, a5 = clean_unique(five, {"v": col("numeric")})
    assert actions_for(a5, "add_missing_flag", "v")
    forty = pd.DataFrame({"v": [np.nan] * 40 + list(range(60))})
    out40, a40 = clean_unique(forty, {"v": col("numeric")})
    assert "v" in out40.columns and not actions_for(a40, "drop_column")
    over = pd.DataFrame({"v": [np.nan] * 41 + list(range(59))})
    out41, _ = clean_unique(over, {"v": col("numeric")})
    assert "v" not in out41.columns


def test_categorical_imputed_with_mode():
    df = pd.DataFrame({"c": ["a"] * 60 + ["b"] * 39 + [None]})
    out, actions = clean_unique(df, {"c": col("categorical")})
    assert out["c"].iloc[-1] == "a"
    assert actions_for(actions, "impute_mode", "c")[0]["rows_affected"] == 1


def test_boolean_coerced_and_imputed():
    df = pd.DataFrame({"f": ["Yes", "no", "Y", "N", "yes", "no", "yes", "1", "0", "yes", "maybe"] * 10})
    out, actions = clean_unique(df, {"f": col("boolean")})
    assert set(out["f"].unique()) <= {True, False}
    assert actions_for(actions, "coerce_type", "f")


def test_datetime_missing_reported_not_imputed():
    df = pd.DataFrame({"d": ["2024-01-05", "Jan 6, 2024", None, "2024-01-08"] * 5})
    out, actions = clean_unique(df, {"d": col("datetime")})
    assert out["d"].isna().sum() == 5
    assert pd.api.types.is_datetime64_any_dtype(out["d"])
    assert actions_for(actions, "report_missing_dates", "d")[0]["rows_affected"] == 5
    assert not actions_for(actions, "impute_median", "d") and "d_was_missing" not in out.columns


def test_excluded_columns_untouched():
    df = pd.DataFrame({"order_id": [" A1 ", None, "A3", "A4"] * 5, "x": range(20)})
    out, actions = clean_unique(df, {"order_id": col("id", "order_id"), "x": col("numeric")})
    assert out["order_id"].isna().sum() == 5
    assert out["order_id"].dropna().tolist()[:3] == ["A1", "A3", "A4"]
    assert not [a for a in actions if a["column"] == "order_id" and a["action"] != "trim_whitespace"]
    assert "order_id_was_missing" not in out.columns


def test_outliers_flagged_not_removed():
    df = pd.DataFrame({"v": [float(x) for x in range(100, 120)] + [5000.0]})  # > 10 distinct: a measurement, not a scale
    out, actions = clean_unique(df, {"v": col("numeric")})
    assert len(out) == 21
    assert out["is_outlier_v"].sum() == 1 and bool(out["is_outlier_v"].iloc[-1])
    assert actions_for(actions, "flag_outliers", "v")[0]["rows_affected"] == 1


def test_rating_scale_with_missing_not_flagged():
    vals = [float(i % 5 + 1) for i in range(100)]
    df = pd.DataFrame({"r": vals})
    df.loc[df.index % 100 < 18, "r"] = np.nan  # 18% missing
    for role in (None, "rating"):
        out, actions = clean_unique(df, {"r": col("numeric", role)})
        assert not actions_for(actions, "flag_outliers")
        assert "is_outlier_r" not in out.columns


def test_continuous_with_many_missing_flags_only_true_extremes():
    rng = np.random.default_rng(0)
    vals = pd.Series(rng.normal(100, 10, 200).round(2))
    vals.iloc[[5, 6]] = [1000.0, -900.0]  # true extremes
    missing = pd.Series(False, index=vals.index)
    missing.iloc[rng.choice(np.arange(10, 200), 60, replace=False)] = True  # 30% missing
    df = pd.DataFrame({"v": vals.mask(missing)})
    out, actions = clean_unique(df, {"v": col("numeric")})
    flagged = out["is_outlier_v"]
    assert set(out.index[flagged]) == {5, 6}
    assert not (flagged & missing).any()
    assert actions_for(actions, "flag_outliers", "v")[0]["rows_affected"] == 2


def test_no_outlier_column_when_none():
    df = pd.DataFrame({"v": [10.0, 11, 12, 10, 11, 12]})
    out, _ = clean_unique(df, {"v": col("numeric")})
    assert "is_outlier_v" not in out.columns


def test_lat_long_not_outlier_flagged():
    df = pd.DataFrame({"lat": [10.0, 11, 12, 10, 11, 12, 10, 11, 12, 80], "lon": [1.0, 2, 1, 2, 1, 2, 1, 2, 1, 170]})
    out, _ = clean_unique(df, {"lat": col("numeric", "latitude"), "lon": col("numeric", "longitude")})
    assert not [c for c in out.columns if c.startswith("is_outlier_")]


def test_columns_never_renamed():
    df = pd.DataFrame({"Weird Name ": [1.0, 2, 3], "b": ["x", "y", "z"]})
    out, _ = clean_unique(df, {"Weird Name ": col("numeric"), "b": col("categorical")})
    assert list(out.columns[:2]) == ["Weird Name ", "b"]


def test_unparseable_numeric_column_dropped():
    df = pd.DataFrame({"n": ["abc", "def", "ghi", "jkl"] * 5, "ok": range(20)})
    out, actions = clean_unique(df, {"n": col("numeric"), "ok": col("numeric")})
    assert "n" not in out.columns
    drop = actions_for(actions, "drop_column", "n")[0]
    assert "could not be parsed" in drop["detail"]


def test_input_frame_not_mutated():
    df = pd.DataFrame({"c": [" a", "a", None], "n": ["$1", "2", "3"]})
    before = df.copy()
    clean_dataframe(df, {"c": col("categorical"), "n": col("numeric")})
    pd.testing.assert_frame_equal(df, before)


def _ctx(columns, raw=None):
    return StageContext(columns=columns, niches=[], run_id=uuid.uuid4(), raw_df=raw)


def test_stage_payload_shape_and_summary():
    df = pd.DataFrame({"a": [1.0, 1, 2, 3, 100], "b": ["x ", "q", "y", "z", "w"]})
    df = pd.concat([df, df.iloc[[0]]], ignore_index=True)
    res = cleaning_stage(df, _ctx({"a": col("numeric"), "b": col("categorical")}))
    p = res.payload
    assert p["rows_before"] == 6 and p["rows_after"] == len(res.df) and p["cols_before"] == 2
    assert p["cols_after"] == res.df.shape[1]
    assert set(p) >= {"actions", "dropped_columns", "added_columns", "summary"}
    assert p["summary"]["drop_duplicates"] == 1
    assert p["added_columns"] == [c for c in res.df.columns if c not in df.columns]
    for a in p["actions"]:
        assert set(a) == {"action", "column", "rows_affected", "detail"}
        assert isinstance(a["rows_affected"], int)
    json.dumps(p)


def test_clean_performance_50k_rows():
    rng = np.random.default_rng(1)
    n = 50_000
    data, cols = {}, {}
    for i in range(60):
        kind = i % 5
        name = f"c{i}"
        if kind == 0:
            v = rng.normal(100, 20, n)
            v[rng.random(n) < 0.03] = np.nan
            data[name], cols[name] = v, col("numeric")
        elif kind == 1:
            data[name] = np.where(rng.random(n) < 0.1, "$" + pd.Series(rng.integers(1, 9999, n)).astype(str), "12.5")
            cols[name] = col("numeric")
        elif kind == 2:
            v = rng.choice([" North", "north", "South ", "East", "WEST", None], n)
            data[name], cols[name] = v, col("categorical")
        elif kind == 3:
            d = pd.Series(pd.date_range("2023-01-01", periods=n, freq="min").strftime("%Y-%m-%d %H:%M"))
            d[rng.random(n) < 0.02] = None
            data[name], cols[name] = d, col("datetime")
        else:
            data[name], cols[name] = rng.choice(["yes", "no", "Y", None], n), col("boolean")
    df = pd.DataFrame(data)
    start = time.perf_counter()
    res = cleaning_stage(df, _ctx(cols))
    elapsed = time.perf_counter() - start
    print(f"cleaning 50k x 60: {elapsed:.2f}s")
    assert elapsed < 20
    assert res.df.shape[0] <= n


def test_payload_has_no_raw_values():
    df = pd.DataFrame({
        "city": ["Zanzibarton", "zanzibarton ", "Quetzalville", "Quetzalville"] * 5,
        "amt": ["$98765.43", "1234.5", "777.25", "555.5"] * 5,
        "n": ["secretword"] * 20,
    })
    res = cleaning_stage(df, _ctx({"city": col("categorical"), "amt": col("numeric"), "n": col("numeric")}))
    text = json.dumps(res.payload)
    for needle in ("Zanzibarton", "Quetzalville", "98765", "1234.5", "secretword"):
        assert needle not in text


# ---------------------------------------------------------------- final-review regressions

def _both(df, columns):
    """(cleaning rows_affected for normalize_categories, quality consistency score) on the same frame."""
    from app.pipeline.quality import quality_scores

    _, actions = clean_unique(df, columns)
    found = actions_for(actions, "normalize_categories", "c")
    return (found[0]["rows_affected"] if found else 0), quality_scores(df, columns)["dimensions"]["consistency"]


def test_tied_variants_left_alone_by_cleaning_and_quality():
    df = pd.DataFrame({"c": ["Lahore"] * 5 + ["lahore"] * 5})
    out, actions = clean_unique(df, {"c": col("categorical")})
    assert actions_for(actions, "normalize_categories") == []
    assert set(out["c"]) == {"Lahore", "lahore"}
    assert _both(df, {"c": col("categorical")}) == (0, 100.0)


def test_clear_majority_variants_agree_between_cleaning_and_quality():
    df = pd.DataFrame({"c": ["Lahore"] * 6 + ["lahore"] * 3 + ["LAHORE"] * 1})
    rows, consistency = _both(df, {"c": col("categorical")})
    assert rows == 4 and consistency == 60.0  # same 4 rows counted by both


def test_pristine_frame_has_no_coerce_actions():
    df = pd.DataFrame({
        "n": ["1", "2.5", "3"], "f": [1.5, 2.0, 3.0],
        "d": ["2024-01-01", "2024-02-01T10:00:00", "2024-03-01 10:00"],
        "dt": pd.to_datetime(["2024-01-01", "2024-01-02", "2024-01-03"]),
        "b1": ["true", "False", "TRUE"], "b2": [0, 1, 1], "b3": [True, False, True],
    })
    cols = {"n": col("numeric"), "f": col("numeric"), "d": col("datetime"), "dt": col("datetime"),
            "b1": col("boolean"), "b2": col("boolean"), "b3": col("boolean")}
    _, actions = clean_unique(df, cols)
    assert actions_for(actions, "coerce_type") == []


def test_coerce_counts_only_changed_representations():
    df = pd.DataFrame({
        "n": ["$1,200", "5", "10%", "3 units"],
        "d": ["2024-01-01", "01/02/2024", "March 3, 2024", "2024-04-04"],
        "b": ["yes", "No", "y", "true"],
    })
    cols = {"n": col("numeric"), "d": col("datetime"), "b": col("boolean")}
    _, actions = clean_unique(df, cols)
    n = actions_for(actions, "coerce_type", "n")[0]
    assert n["rows_affected"] == 2 + 1 and "could not be parsed" in n["detail"]  # $1,200 and 10% changed, "3 units" unparsed
    assert actions_for(actions, "coerce_type", "d")[0]["rows_affected"] == 2
    b = actions_for(actions, "coerce_type", "b")[0]
    assert b["rows_affected"] == 3 and "yes/no" in b["detail"]


def test_non_finite_numbers_are_unparsed_and_imputed():
    df = pd.DataFrame({"x": [1.0, 2.0, np.inf, -np.inf, 3.0, 4.0, 5.0, 6.0],
                       "s": ["1", "Infinity", "-inf", "4", "2", "3", "5", "6"]})
    out, actions = clean_unique(df, {"x": col("numeric"), "s": col("numeric")})
    for name in ("x", "s"):
        assert np.isfinite(out[name]).all()
        action = actions_for(actions, "coerce_type", name)[0]
        assert action["rows_affected"] >= 2 and "could not be parsed" in action["detail"]


def test_blank_to_nan_handles_mixed_object_columns():
    from app.pipeline.clean import blank_to_nan

    df = pd.DataFrame({"m": [1, "", "  ", "x", None, 2.5]})
    out = blank_to_nan(df, {"m": col("numeric")})
    assert out["m"].isna().tolist() == [False, True, True, False, True, False]
    assert df["m"].iloc[1] == ""  # input untouched


def test_stage_payload_has_no_nan_or_inf():
    df = pd.DataFrame({"x": [1.0, np.inf, np.nan, 4.0, 5.0, 100.0], "c": ["a", "A", "a", None, "b", "b"]})
    cols = {"x": col("numeric"), "c": col("categorical")}
    res = cleaning_stage(df, StageContext(columns=cols, niches=[], run_id=uuid.uuid4(), raw_df=df))
    json.dumps(res.payload, allow_nan=False)
