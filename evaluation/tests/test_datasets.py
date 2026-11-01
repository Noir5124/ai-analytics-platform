import numpy as np
import pandas as pd
import pytest

from app.niches.registry import NICHE_IDS
from evaluation.datasets import (REGISTRY, frame_digest, load_dataset, load_lock, lock_mismatch, sample_rows)
from evaluation.tests.helpers import make_spec


def test_registry_keys_and_required_fields():
    assert len(set(REGISTRY)) == len(REGISTRY)
    for key, s in REGISTRY.items():
        assert s.key == key and s.title and s.licence and s.niches and s.target and s.why and callable(s.loader), key
        assert s.source in ("openml", "uci", "sklearn", "repo") and s.task in ("regression", "classification")
        assert set(s.traits) <= {"numeric", "categorical_heavy", "date", "entities", "leak_trap", "messy", "imbalanced",
                                 "skewed", "small"}, key
        assert ("date" in s.traits) == bool(s.time_column), key
        assert ("entities" in s.traits) == bool(s.group_column), key
    assert sum("autogluon" in s.references for s in REGISTRY.values()) <= 4


def test_registry_covers_niches_tasks_and_traits():
    niches = {n for s in REGISTRY.values() for n in s.niches}
    assert {"sales_retail", "delivery_logistics", "supply_chain", "hr_employee", "finance", "marketing",
            "healthcare_ops"} <= niches
    assert {s.task for s in REGISTRY.values()} == {"regression", "classification"}
    assert sum("date" in s.traits for s in REGISTRY.values()) >= 3
    assert sum("entities" in s.traits for s in REGISTRY.values()) >= 2
    assert any("leak_trap" in s.traits for s in REGISTRY.values())
    assert any("messy" in s.traits for s in REGISTRY.values())
    assert 12 <= len(REGISTRY) <= 16
    assert {"supply_chain_cost", "supply_chain_late"} <= set(REGISTRY)


def test_niche_ids_exist_in_app():
    for s in REGISTRY.values():
        assert set(s.niches) <= set(NICHE_IDS), s.key
        assert ("other" not in s.niches) or s.niches == ["other"]
        assert 1 <= len(s.niches) <= 3


def _frame(n=1000):
    rng = np.random.default_rng(0)
    return pd.DataFrame({"cust": rng.integers(0, 100, n), "v": rng.normal(size=n)}, index=np.arange(n) + 5)


def test_sample_rows_noop_below_cap():
    df = _frame(200)
    out, sampled = sample_rows(df, make_spec(), 500)
    assert out is df and sampled is False


def test_sample_rows_is_deterministic_and_keeps_order_and_labels():
    df = _frame()
    a, sa = sample_rows(df, make_spec(), 300)
    b, _ = sample_rows(df, make_spec(), 300)
    assert sa and len(a) == 300 and a.index.equals(b.index) and a.index.is_monotonic_increasing
    assert set(a.index) <= set(df.index)
    c, _ = sample_rows(df, make_spec(), 300, seed=1)
    assert not c.index.equals(a.index)


def test_sample_rows_keeps_whole_entities():
    df = _frame()
    out, sampled = sample_rows(df, make_spec(group_column="cust"), 300)
    assert sampled and 0 < len(out) <= 300
    kept = set(out["cust"])
    assert (out["cust"].value_counts() == df[df["cust"].isin(kept)]["cust"].value_counts()).all()
    again, _ = sample_rows(df, make_spec(group_column="cust"), 300)
    assert again.index.equals(out.index)


def test_sample_rows_treats_missing_entity_ids_as_separate_entities():
    df = _frame().assign(cust=lambda d: d["cust"].where(d["cust"] % 2 == 0))
    out, _ = sample_rows(df, make_spec(group_column="cust"), 300)
    assert len(out) <= 300 and out["cust"].isna().any()


def test_repo_supply_chain_loads_with_target_columns():
    for key in ("supply_chain_cost", "supply_chain_late"):
        spec = REGISTRY[key]
        df = load_dataset(key, check_lock=False)
        assert spec.target in df.columns and spec.time_column in df.columns
        assert df.attrs["rows_loaded"] == 5040 and df.attrs["sampled"] is False and len(df) == 5040


def test_lock_mismatch_reports_drift_and_unlocked_keys():
    df = pd.DataFrame({"a": [1, 2, 3]})
    lock = {"k": frame_digest(df)}
    assert lock_mismatch("k", df, lock) is None
    assert "changed" in lock_mismatch("k", df.assign(a=[1, 2, 4]), lock)
    assert "not in" in lock_mismatch("other", df, lock)


@pytest.mark.network
@pytest.mark.parametrize("key", list(REGISTRY))
def test_download_matches_lock_and_has_target(key):
    spec = REGISTRY[key]
    df = load_dataset(key, check_lock=False)
    assert spec.target in df.columns and len(df) >= 100
    if spec.time_column:
        assert spec.time_column in df.columns
        assert pd.to_datetime(df[spec.time_column], errors="coerce", format="mixed").notna().mean() > 0.9
    if spec.group_column:
        assert spec.group_column in df.columns
    full = REGISTRY[key].loader(__import__("pathlib").Path("evaluation/.cache"))
    message = lock_mismatch(key, full, load_lock())
    assert message is None, message
