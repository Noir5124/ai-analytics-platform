import numpy as np
import pandas as pd

from app.models.train import train_and_select
from app.models.validation import choose_validation, shuffled_validation


def _cols(**extra):
    return {"when": {"type": "datetime", "role": "date"}, **extra}


def trending(n=600, seed=0):
    """Rows ordered by date; the target drifts upward over time, so earlier periods do not describe later ones."""
    rng = np.random.default_rng(seed)
    t = np.arange(n)
    df = pd.DataFrame({"when": pd.Timestamp("2023-01-01") + pd.to_timedelta(t, unit="D"),
                       "a": rng.normal(size=n)})
    X = pd.DataFrame({"a": df["a"], "t": t / n})
    return df, X, pd.Series(0.2 * df["a"] + 6 * (t / n) ** 2 + rng.normal(scale=0.3, size=n))


def test_time_axis_selects_time_validation_and_lowers_score():
    df, X, y = trending()
    # shuffle the upload order: validation must still order by the date column
    perm = np.random.default_rng(1).permutation(len(df))
    df, X, y = (f.iloc[perm].reset_index(drop=True) for f in (df, X, y))
    v = choose_validation(df, _cols(), "regression", y)
    assert v.kind == "time" and v.column == "when" and "later periods" in v.reason
    timed, _ = train_and_select(X, y, "regression", v)
    shuffled, _ = train_and_select(X, y, "regression", shuffled_validation("regression"))
    assert timed["validation"]["kind"] == "time" and timed["validation"]["column"] == "when"
    assert shuffled["validation"]["kind"] == "kfold"

    def best(r):
        return max(m["metrics"]["r2"]["mean"] for m in r["leaderboard"] if m["model"] != "baseline")

    assert best(timed) < best(shuffled)


def test_time_rows_without_a_date_are_dropped_and_reported():
    df, X, y = trending(400)
    df.loc[:19, "when"] = pd.NaT
    v = choose_validation(df, _cols(), "regression", y)
    res, _ = train_and_select(X, y, "regression", v)
    assert v.kind == "time" and res["validation"]["rows_without_time"] == 20 and res["rows_used"] == 380


def test_holdout_and_splits_are_forward_for_time():
    df, X, y = trending(300)
    v = choose_validation(df, _cols(), "regression", y)
    tr, te = v.holdout_split(X, y)
    assert tr.max() < te.min() and len(te) == 60
    for a, b in v.splits(X, y):
        assert a.max() < b.min()


def test_time_falls_back_when_early_training_parts_miss_a_class():
    n = 300
    df = pd.DataFrame({"when": pd.Timestamp("2023-01-01") + pd.to_timedelta(np.arange(n), unit="D")})
    y = pd.Series(["a"] * 200 + ["b"] * 100)  # class b only appears late
    assert choose_validation(df, _cols(), "classification", y).kind == "stratified"


def customer_frame(n_customers=60, per=10, seed=0):
    rng = np.random.default_rng(seed)
    cust = np.repeat(np.arange(n_customers), per)
    effect = rng.normal(scale=3, size=n_customers)[cust]
    df = pd.DataFrame({"customer_id": [f"c{c}" for c in cust]})
    X = pd.DataFrame({"cid": cust.astype(float), "noise": rng.normal(size=len(cust))})
    return df, X, pd.Series(effect + rng.normal(scale=0.3, size=len(cust)))


def test_repeated_entity_ids_select_group_validation_and_no_customer_in_both_parts():
    df, X, y = customer_frame()
    cols = {"customer_id": {"type": "id", "role": "customer_id"}}
    v = choose_validation(df, cols, "regression", y)
    assert v.kind == "group" and v.column == "customer_id"
    for a, b in v.splits(X, y) + [v.holdout_split(X, y)]:
        assert not set(v.values[a]) & set(v.values[b])
    # a model that memorises the customer (its numeric code) looks great shuffled and useless on unseen customers
    grouped, _ = train_and_select(X, y, "regression", v)
    shuffled, _ = train_and_select(X, y, "regression", shuffled_validation("regression"))

    def rf(r):
        return next(m for m in r["leaderboard"] if m["model"] == "random_forest")["metrics"]["r2"]["mean"]

    assert rf(grouped) < rf(shuffled) - 0.3
    assert grouped["validation"] == {"kind": "group", "column": "customer_id", "reason": v.reason}


def test_unique_ids_do_not_trigger_group_validation():
    df = pd.DataFrame({"customer_id": [f"c{i}" for i in range(300)]})
    cols = {"customer_id": {"type": "id", "role": "customer_id"}}
    assert choose_validation(df, cols, "regression", pd.Series(range(300))).kind == "kfold"


def test_classification_group_and_default_kinds():
    df, X, _ = customer_frame()
    y = pd.Series(np.where(X["noise"] > 0, "p", "q"))
    cols = {"customer_id": {"type": "id", "role": "customer_id"}}
    v = choose_validation(df, cols, "classification", y)
    assert v.kind == "group"
    assert choose_validation(df, {}, "classification", y).kind == "stratified"
    res, _ = train_and_select(X, y, "classification", v)
    assert res["validation"]["kind"] == "group"


def _capture_learning_curve(monkeypatch, X, y, v):
    from app.models import train

    seen = {}
    real = train.learning_curve

    def spy(est, X_, y_, **kw):
        seen.update(kw)
        return real(est, X_, y_, **kw)

    monkeypatch.setattr(train, "learning_curve", spy)
    train_and_select(X, y, "regression", v)
    return seen


def test_learning_curve_under_time_validation_trains_only_on_earlier_rows(monkeypatch):
    df, X, y = trending(300)
    v = choose_validation(df, _cols(), "regression", y)
    kw = _capture_learning_curve(monkeypatch, X, y, v)
    assert kw["shuffle"] is False and kw["groups"] is None
    for tr, te in kw["cv"].split(X, y):
        assert tr.max() < te.min()


def test_learning_curve_under_group_validation_never_shares_a_group(monkeypatch):
    df, X, y = customer_frame()
    v = choose_validation(df, {"customer_id": {"type": "id", "role": "customer_id"}}, "regression", y)
    kw = _capture_learning_curve(monkeypatch, X, y, v)
    assert kw["groups"] is not None and len(kw["groups"]) == len(y)
    for tr, te in kw["cv"].split(X, y, kw["groups"]):
        assert not set(kw["groups"][tr]) & set(kw["groups"][te])
