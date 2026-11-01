import numpy as np
import pandas as pd

from app.pipeline.clean import clean_dataframe
from app.pipeline.profile import profile_dataframe
from app.models.prediction_stage import prediction_stage
from evaluation.outer import score_outer, split_outer
from evaluation.tests.helpers import make_spec, regression_frame
from evaluation.runner import prepare_stage


def test_outer_split_is_deterministic_and_disjoint():
    df = regression_frame(500)
    spec = make_spec()
    tr1, te1 = split_outer(df, spec)
    tr2, te2 = split_outer(df, spec)
    assert te1.index.equals(te2.index) and tr1.index.equals(tr2.index)
    assert set(tr1.index).isdisjoint(te1.index) and len(tr1) + len(te1) == len(df)
    assert abs(len(te1) - 100) <= 1
    _, other = split_outer(df, spec, seed=7)
    assert not other.index.equals(te1.index)


def test_outer_split_stratifies_classification():
    df = regression_frame(500).assign(churn=lambda d: np.where(np.arange(len(d)) % 10 == 0, "yes", "no"))
    _, te = split_outer(df, make_spec(target="churn", task="classification"))
    assert (te["churn"] == "yes").sum() == 10


def test_outer_split_by_time_puts_latest_rows_in_test():
    df = regression_frame(500).sample(frac=1, random_state=3)
    tr, te = split_outer(df, make_spec(time_column="order_date"))
    assert pd.to_datetime(te["order_date"]).min() >= pd.to_datetime(tr["order_date"]).max()
    assert abs(len(te) - 100) <= 1


def test_outer_split_by_group_keeps_entities_apart():
    df = regression_frame(500)
    tr, te = split_outer(df, make_spec(group_column="customer_id"))
    assert set(tr["customer_id"]).isdisjoint(te["customer_id"])
    assert len(te) > 0 and len(tr) > len(te)


def _fit(df, spec):
    train_raw, test_raw = split_outer(df, spec)
    payload, pipeline, columns, train_y, _ = prepare_stage(spec, train_raw)
    return payload, pipeline, columns, train_y, test_raw


def test_outer_score_uses_train_profile_only():
    spec = make_spec()
    df = regression_frame(600)
    train_raw, test_raw = split_outer(df, spec)
    test_raw = test_raw.copy()
    test_raw.iloc[0, test_raw.columns.get_loc("region")] = "never_seen_region"
    test_raw.iloc[1, test_raw.columns.get_loc("price")] = None
    test_raw.iloc[2, test_raw.columns.get_loc("region")] = ""
    payload, pipeline, columns, train_y, _ = prepare_stage(spec, train_raw)
    out = score_outer(payload, pipeline, test_raw, columns, spec, train_y=train_y)
    assert np.isfinite(out["score"]) and np.isfinite(out["gain"]) and out["n_test"] == len(test_raw)
    assert out["gain"] > 0.2  # real signal in a, b


def test_planted_target_copy_is_excluded_and_does_not_inflate_outer_score():
    df = regression_frame(600)
    df["y_copy"] = df["y"]
    spec = make_spec()
    train_raw, test_raw = split_outer(df, spec)
    payload, pipeline, columns, train_y, _ = prepare_stage(spec, train_raw)
    assert "y_copy" in {e["column"] for e in payload["excluded_features"]}
    out = score_outer(payload, pipeline, test_raw, columns, spec, train_y=train_y)
    assert out["gain"] < 0.9
