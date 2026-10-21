import numpy as np
import pandas as pd
import pytest

from app.models.features import PredictionError, build_dataset, imputed_target_mask
from app.pipeline.profile import profile_dataframe
from tests.models.helpers import synthetic


def cols(df):
    return profile_dataframe(df, ["sales_retail"])["columns"]


def test_dates_become_month_and_dayofweek_and_ids_excluded():
    df = synthetic().assign(order_id=[f"ORD-{i}" for i in range(600)], y=lambda d: d.a * 2 + d.b)
    X, y, task, excluded, used, dropped = build_dataset(df, cols(df), "y", "when")
    assert task == "regression" and used == 600 and dropped == 0
    assert {"a", "b", "grp", "when_month", "when_dayofweek"} == set(X.columns)
    assert {"column": "order_id", "reason": "identifier"} in excluded


def test_cleaning_flags_and_other_dates_excluded():
    df = synthetic().assign(y=lambda d: d.a, a_was_missing=False, is_outlier_a=False,
                            other=lambda d: d["when"] + pd.Timedelta(3, unit="D"))
    excluded = build_dataset(df, cols(df), "y", "when")[3]
    reasons = {e["column"]: e["reason"] for e in excluded}
    assert reasons["a_was_missing"] == reasons["is_outlier_a"] == "added by cleaning"
    assert reasons["other"].startswith("date column")


def test_bool_target_labels_are_strings():
    df = synthetic().assign(flag=lambda d: d.a > 0)
    _X, y, task, *_ = build_dataset(df, cols(df), "flag", "when")
    assert task == "classification" and set(y) == {"true", "false"}


def test_imputed_target_rows_dropped():
    df = synthetic().assign(y=lambda d: d.a)
    flag = pd.Series(False, index=df.index)
    flag.iloc[:50] = True
    X, y, _t, _e, used, dropped = build_dataset(df, cols(df), "y", "when", flag)
    assert used == 550 and dropped == 50 and len(X) == len(y) == 550
    assert np.array_equal(y.to_numpy(), df["y"].iloc[50:].to_numpy())  # the filled-in rows are gone


def test_imputed_mask_from_raw_frame_when_no_flag():
    raw = synthetic().assign(y=lambda d: d.a)
    raw.loc[raw.index[:10], "y"] = np.nan  # under 5% missing: cleaning fills silently and adds no flag
    cleaned = raw.assign(y=raw["y"].fillna(0.0))
    mask = imputed_target_mask(cleaned, raw, cols(raw), "y", expected_imputed=10)
    assert mask.sum() == 10 and mask.iloc[:10].all()


def test_imputed_mask_flag_column_wins():
    df = synthetic().assign(y=1.0, y_was_missing=lambda d: d.index < 5)
    assert imputed_target_mask(df, None, {}, "y").sum() == 5


def test_imputed_mask_refuses_when_rows_cannot_be_matched():
    raw = synthetic().assign(y=lambda d: d.a)
    raw.loc[raw.index[:10], "y"] = np.nan
    with pytest.raises(PredictionError, match="filled in"):
        imputed_target_mask(raw.iloc[:300].reset_index(drop=True), raw, cols(raw), "y")


def test_too_many_classes_rejected():
    df = synthetic().assign(k=[f"c{i % 25}" for i in range(600)])
    with pytest.raises(PredictionError, match="too many classes"):
        build_dataset(df, cols(df), "k", "when")


def test_rare_class_rejected():
    df = synthetic().assign(k=["rare"] * 5 + ["common"] * 300 + ["other"] * 295)
    with pytest.raises(PredictionError, match="rare class"):
        build_dataset(df, cols(df), "k", "when")


def test_too_few_rows_rejected():
    df = synthetic(n=60).assign(y=lambda d: d.a)
    with pytest.raises(PredictionError, match="at least 100"):
        build_dataset(df, cols(df), "y", "when")


def test_does_not_mutate_input():
    df = synthetic().assign(y=lambda d: d.a)
    before = df.copy()
    build_dataset(df, cols(df), "y", "when")
    pd.testing.assert_frame_equal(df, before)
