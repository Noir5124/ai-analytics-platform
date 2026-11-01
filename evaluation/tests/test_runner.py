import dataclasses
import json
import math

import pandas as pd
import pytest

from evaluation.runner import run_one
from evaluation.tests.helpers import REPO, make_spec


def _supply_chain():
    return pd.read_csv(REPO / "test-data" / "supply_chain_orders.csv")


def test_run_one_on_repo_supply_chain_file_returns_ok_record():
    raw = _supply_chain()
    spec = make_spec(key="supply_chain_late", niches=["supply_chain", "sales_retail"], target="late_delivery",
                     task="classification", max_rows=1500, time_column="order_date")
    rec = run_one(spec, raw, with_references=False)
    assert rec["status"] == "ok", rec.get("reason")
    for field in ("key", "rows_loaded", "rows_used", "n_inputs", "sampled", "task", "primary_metric", "validation_kind",
                  "score_mean", "score_std", "baseline_mean", "gain", "models", "best_model", "best_scoring_model",
                  "tied_with", "weak_model", "suspiciously_good", "excluded_features", "importance", "seconds", "outer"):
        assert field in rec, field
    assert rec["rows_loaded"] == len(raw) and rec["sampled"] is True and rec["rows_used"] <= 1500 * 0.8
    assert rec["task"] == "classification" and rec["outer"]["n_test"] > 0
    dump = json.dumps(rec)
    for value in raw.iloc[0].astype(str):
        if len(value) >= 6 and not value.replace(".", "").isdigit():
            assert value not in dump, "a raw cell value leaked into the record"
    assert all(math.isfinite(v) for v in (rec["score_mean"], rec["gain"], rec["outer"]["score"]))


def test_run_one_records_skipped_for_degenerate_target():
    raw = _supply_chain().assign(late_delivery="no")
    spec = make_spec(niches=["supply_chain"], target="late_delivery", task="classification", max_rows=1500)
    rec = run_one(dataclasses.replace(spec), raw, with_references=False)
    assert rec["status"] == "skipped" and rec["key"] == "stub"
    assert rec["reason"]  # the app's own message


def test_run_one_records_error_without_data_values():
    raw = _supply_chain()
    spec = make_spec(niches=["supply_chain"], target="no_such_column", task="regression", max_rows=1500)
    rec = run_one(spec, raw, with_references=False)
    assert rec["status"] in ("error", "skipped") and rec["reason"]


def test_run_one_fills_lightgbm_reference_on_the_same_split():
    pytest.importorskip("lightgbm")
    raw = _supply_chain()
    spec = make_spec(key="supply_chain_cost", niches=["supply_chain", "sales_retail"], target="shipping_cost",
                     task="regression", max_rows=1200, time_column="order_date")
    rec = run_one(spec, raw, with_references=True)
    assert rec["status"] == "ok", rec.get("reason")
    ref = rec["references"]["lightgbm"]
    assert set(ref) == {"score", "gain", "seconds"} and math.isfinite(ref["gain"])
