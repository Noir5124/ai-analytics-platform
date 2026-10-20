import json
import uuid

import numpy as np
import pandas as pd
import pytest

from app.pipeline import stages
from app.pipeline.clean import cleaning_stage
from app.pipeline.quality import quality_scores, quality_stage
from app.pipeline.stages import StageContext
from tests.conftest import sample_path
from tests.datasets.test_datasets_api import auth_headers, upload
from tests.runs.helpers import boom_stage


def col(type_, role=None):
    usage = {"numeric": "measure", "categorical": "dimension", "boolean": "flag", "datetime": "time"}.get(type_, "excluded")
    return {"type": type_, "role": role, "usage": "kpi_role" if role else usage}


def _ctx(columns, raw=None, warnings_from=None):
    return StageContext(columns=columns, niches=[], run_id=uuid.uuid4(), raw_df=raw, warnings_from=warnings_from or {})


def issues_for(result, column, kind):
    return [i for i in result["issues"] if i["column"] == column and i["issue"] == kind]


def test_perfect_frame_scores_100():
    df = pd.DataFrame({"a": [1.0, 2, 3, 4], "b": ["x", "y", "x", "z"], "d": pd.to_datetime(["2024-01-01"] * 3 + ["2024-02-01"])})
    res = quality_scores(df, {"a": col("numeric"), "b": col("categorical"), "d": col("datetime")})
    assert res["overall"] == 100.0
    assert res["dimensions"] == {"completeness": 100.0, "uniqueness": 100.0, "validity": 100.0,
                                 "consistency": 100.0, "timeliness": 100.0}
    assert res["issues"] == [] and res["row_count"] == 4 and res["col_count"] == 3


def test_completeness_counts_missing():
    df = pd.DataFrame({"a": [1.0, np.nan] + list(range(2, 10)), "b": [float(i) for i in range(10)]})
    df["b"] = df["b"] * 2 + 100  # distinct rows
    res = quality_scores(df, {"a": col("numeric"), "b": col("numeric")})
    assert res["dimensions"]["completeness"] == 95.0  # 1 of 20 cells
    big = pd.DataFrame({"a": [np.nan] * 2 + [1.0] * 8, "b": range(10)})
    assert quality_scores(big, {"a": col("numeric"), "b": col("numeric")})["dimensions"]["completeness"] == 90.0
    assert issues_for(res, "a", "missing")[0]["count"] == 1


def test_excluded_columns_ignored():
    df = pd.DataFrame({"id": [None, None, "a", "b"], "a": [1.0, 2, 3, 4]})
    res = quality_scores(df, {"id": col("id"), "a": col("numeric")})
    assert res["dimensions"]["completeness"] == 100.0 and res["issues"] == []


def test_validity_respects_non_negative():
    df = pd.DataFrame({"cost": [10.0, -5, 20, -1, 30, 40, 50, 60, 70, 80]})
    res = quality_scores(df, {"cost": col("numeric", "cost")})
    assert res["dimensions"]["validity"] == 80.0
    assert issues_for(res, "cost", "invalid")[0]["count"] == 2


def test_validity_value_range_and_unparsed_text():
    df = pd.DataFrame({"lat": [10.0, 95.0, 20.0, 30.0], "n": ["1", "abc", "3", "4"]})
    res = quality_scores(df, {"lat": col("numeric", "latitude"), "n": col("numeric")})
    assert issues_for(res, "lat", "invalid")[0]["count"] == 1
    assert issues_for(res, "n", "invalid")[0]["count"] == 1
    assert res["dimensions"]["validity"] == 75.0


def test_consistency_counts_case_variants():
    df = pd.DataFrame({"s": ["Delivered"] * 6 + ["delivered", " Delivered", "LATE", "late"], "x": range(10)})
    res = quality_scores(df, {"s": col("categorical"), "x": col("numeric")})
    # variants: "delivered", " Delivered" (strictly less frequent than "Delivered"); the LATE/late tie is not counted
    assert issues_for(res, "s", "inconsistent")[0]["count"] == 2
    assert res["dimensions"]["consistency"] == 80.0


def test_consistency_ties_are_not_variants():
    df = pd.DataFrame({"s": ["a b", "A  B", "c", "d"], "x": range(4)})
    res = quality_scores(df, {"s": col("categorical"), "x": col("numeric")})
    assert res["dimensions"]["consistency"] == 100.0 and not issues_for(res, "s", "inconsistent")


def test_timeliness_future_dates():
    dates = pd.to_datetime(["2024-01-01", "2099-01-01", "1850-01-01", "2024-03-01"])
    res = quality_scores(pd.DataFrame({"d": dates}), {"d": col("datetime")})
    assert res["dimensions"]["timeliness"] == 50.0


def test_quality_without_time_columns():
    df = pd.DataFrame({"a": [1.0, np.nan, 3, 4, 5, 6, 7, 8, 9, 10],
                       "b": ["x"] * 8 + ["X", "y"]})
    res = quality_scores(df, {"a": col("numeric"), "b": col("categorical")})
    assert "timeliness" not in res["dimensions"]
    assert res["dimensions"] == {"completeness": 95.0, "uniqueness": 100.0, "validity": 100.0, "consistency": 90.0}
    # (0.30*95 + 0.25*100 + 0.20*100 + 0.15*90) / 0.90
    assert res["overall"] == 96.7


def test_overall_includes_timeliness_weight():
    dates = pd.to_datetime(["2024-01-01", "2099-01-01"] * 2)
    df = pd.DataFrame({"d": dates, "a": [1.0, 2, 3, 4]})
    res = quality_scores(df, {"d": col("datetime"), "a": col("numeric")})
    assert res["dimensions"]["timeliness"] == 50.0
    assert "consistency" not in res["dimensions"]  # no categorical columns
    assert res["overall"] == 94.1  # (0.30*100 + 0.25*100 + 0.20*100 + 0.10*50) / 0.85


def test_weights_are_not_swapped():
    # validity 50 (2 of 4 negative), uniqueness 75 (one duplicate), completeness 100
    df = pd.DataFrame({"cost": [-1.0, -1.0, 5.0, 6.0]})
    res = quality_scores(df, {"cost": col("numeric", "cost")})
    assert res["dimensions"] == {"completeness": 100.0, "uniqueness": 75.0, "validity": 50.0}
    # (0.30*100 + 0.25*50 + 0.20*75) / 0.75
    assert res["overall"] == 76.7  # a validity/uniqueness weight swap would give 78.3


def test_all_nat_datetime_has_no_timeliness():
    df = pd.DataFrame({"d": pd.to_datetime([None, None]), "a": [1.0, 2.0]})
    res = quality_scores(df, {"d": col("datetime"), "a": col("numeric")})
    assert "timeliness" not in res["dimensions"]


def test_no_scorable_dimension_gives_null_overall():
    res = quality_scores(pd.DataFrame({"a": []}), {"a": col("numeric")})
    assert res["dimensions"] == {} and res["overall"] is None


def test_before_view_counts_blank_strings_as_missing():
    df = pd.DataFrame({"n": ["1", "", "  ", "4"], "c": ["a", "b", "c", "d"]})
    columns = {"n": col("numeric"), "c": col("categorical")}
    p = quality_stage(df.copy(), _ctx(columns, raw=df)).payload["before"]
    assert issues_for(p, "n", "missing")[0]["count"] == 2
    assert not issues_for(p, "n", "invalid")
    assert p["dimensions"]["validity"] == 100.0


def test_uniqueness_counts_duplicate_rows():
    df = pd.DataFrame({"a": [1.0, 1.0, 2.0, 3.0]})
    assert quality_scores(df, {"a": col("numeric")})["dimensions"]["uniqueness"] == 75.0


def test_issue_severity_bands():
    n = 100
    df = pd.DataFrame({f"m{k}": [np.nan] * k + [1.0] * (n - k) for k in (4, 5, 20, 21)})
    df["row"] = range(n)
    cols = {c: col("numeric") for c in df.columns}
    res = quality_scores(df, cols)
    sev = {i["column"]: i["severity"] for i in res["issues"] if i["issue"] == "missing"}
    assert sev == {"m4": "low", "m5": "medium", "m20": "medium", "m21": "high"}
    assert issues_for(res, "m5", "missing")[0]["pct"] == 5.0


def test_outlier_issue_reported():
    df = pd.DataFrame({"v": [float(x) for x in range(100, 120)] + [5000.0]})
    res = quality_scores(df, {"v": col("numeric")})
    assert issues_for(res, "v", "outliers")[0]["count"] == 1


def test_rating_scale_no_outlier_issue():
    r = pd.Series([float(i % 5 + 1) for i in range(100)])
    r[:18] = float("nan")
    for role in (None, "rating"):
        res = quality_scores(pd.DataFrame({"r": r}), {"r": col("numeric", role)})
        assert not issues_for(res, "r", "outliers")


def test_after_scores_use_cleaning_flags_not_imputed_iqr():
    import numpy as np
    rng = np.random.default_rng(1)
    v = pd.Series(rng.normal(100, 10, 200).round(2))
    v.iloc[3] = 2000.0
    v[rng.choice(np.arange(10, 200), 60, replace=False)] = np.nan
    df = pd.DataFrame({"v": v, "_rid": range(200)})
    columns = {"v": col("numeric"), "_rid": col("id")}
    ctx = _ctx(columns, raw=df)
    cleaned = cleaning_stage(df.copy(), ctx)
    after = quality_stage(cleaned.df, ctx).payload["after"]
    flagged = cleaned.df["is_outlier_v"]
    assert bool(flagged.iloc[3])
    assert issues_for(after, "v", "outliers")[0]["count"] == int(flagged.sum())


def _dirty():
    return pd.DataFrame({
        "id": [f"R{i}" for i in range(40)],
        "status": [" Delivered", "delivered", "Delivered", "Delivered"] * 10,
        "amount": ["$1,200", "45", "abc", "30"] * 10,
        "when": ["2024-01-05", "Jan 6, 2024", None, "2024-01-08"] * 10,
    })


def test_quality_stage_before_after_improves():
    df = _dirty()
    df = pd.concat([df, df.iloc[:4]], ignore_index=True)  # duplicate rows
    columns = {"id": col("id"), "status": col("categorical"), "amount": col("numeric"), "when": col("datetime")}
    ctx = _ctx(columns, raw=df)
    cleaned = cleaning_stage(df.copy(), ctx)
    res = quality_stage(cleaned.df, ctx)
    p = res.payload
    assert set(p) == {"before", "after", "delta"}
    assert p["after"]["overall"] >= p["before"]["overall"]
    assert p["delta"] == round(p["after"]["overall"] - p["before"]["overall"], 1)
    assert p["delta"] > 0
    assert p["before"]["dimensions"]["validity"] < 100  # "abc" visible as invalid, not hidden as missing
    assert p["before"]["dimensions"]["consistency"] < p["after"]["dimensions"]["consistency"]
    assert res.warnings == []
    json.dumps(p)
    assert not set(df["status"].unique()) & set(json.dumps(p).split('"'))  # no raw cell values


def test_quality_after_ignores_dropped_and_added_columns():
    df = pd.DataFrame({
        "n": ["x", "y", "z", "w"] * 10,  # numeric-typed text -> dropped by cleaning
        "ok": [float(i) for i in range(40)],
    })
    df.loc[0, "ok"] = 1000.0  # outlier flag column gets added
    columns = {"n": col("numeric"), "ok": col("numeric")}
    ctx = _ctx(columns, raw=df)
    cleaned = cleaning_stage(df.copy(), ctx)
    assert "n" not in cleaned.df.columns and any(c.startswith("is_outlier_") for c in cleaned.df.columns)
    after = quality_stage(cleaned.df, ctx).payload["after"]
    assert after["dimensions"]["completeness"] == 100.0 and after["dimensions"]["validity"] == 100.0


def test_quality_stage_does_not_mutate_raw_frame():
    df = _dirty()
    snapshot = df.copy()
    columns = {"id": col("id"), "status": col("categorical"), "amount": col("numeric"), "when": col("datetime")}
    quality_stage(df.copy(), _ctx(columns, raw=df))
    pd.testing.assert_frame_equal(df, snapshot)


def test_quality_stage_warns_when_cleaning_failed():
    df = _dirty()
    columns = {"id": col("id"), "status": col("categorical"), "amount": col("numeric"), "when": col("datetime")}
    ctx = _ctx(columns, raw=df, warnings_from={"cleaning": "ValueError: Stage failed."})
    res = quality_stage(df.copy(), ctx)
    assert res.warnings == ["cleaning failed — scored raw data"]
    assert res.payload["after"] is None and res.payload["delta"] is None
    assert res.payload["before"]["overall"] is not None


def test_quality_runs_when_cleaning_failed(client, tmp_data_dir, inline_runs, monkeypatch):
    from tests.runs.helpers import make_dataset

    h, ds = make_dataset(client)
    monkeypatch.setattr(stages, "PIPELINE", [("cleaning", boom_stage, "Cleaning"), ("quality", quality_stage, "Quality")])
    rid = client.post("/api/runs", json={"dataset_id": ds, "features": ["data_quality"]}, headers=h).json()["id"]
    run = client.get(f"/api/runs/{rid}", headers=h).json()
    assert run["status"] == "partial" and list(run["stage_errors"]) == ["cleaning"]
    results = client.get(f"/api/runs/{rid}/results", headers=h).json()
    assert "cleaning" not in results
    assert results["quality"]["warnings"] == ["cleaning failed — scored raw data"]
    assert results["quality"]["after"] is None and results["quality"]["delta"] is None
    assert 0 <= results["quality"]["before"]["overall"] <= 100


def test_end_to_end_delivery_logistics_run(client, tmp_data_dir, inline_runs):
    h = auth_headers(client, "e2e@x.com")
    r = upload(client, h, sample_path("delivery_logistics.csv"), "delivery_logistics")
    assert r.status_code == 201
    rid = client.post("/api/runs", json={"dataset_id": r.json()["id"], "features": ["data_quality"]}, headers=h).json()["id"]
    run = client.get(f"/api/runs/{rid}", headers=h).json()
    assert run["status"] == "done", run
    results = client.get(f"/api/runs/{rid}/results", headers=h).json()
    assert "cleaning" in results and "quality" in results
    q = results["quality"]
    assert q["after"]["overall"] >= q["before"]["overall"]
    assert results["cleaning"]["rows_after"] <= results["cleaning"]["rows_before"]


def test_consistency_handles_pandas_string_dtype():
    df = pd.DataFrame({"c": pd.array(["Lahore"] * 6 + ["lahore"] * 2 + ["Karachi"] * 2, dtype="string")})
    res = quality_scores(df, {"c": col("categorical")})
    assert res["dimensions"]["consistency"] == 80.0
    assert issues_for(res, "c", "inconsistent")[0]["count"] == 2


def test_non_finite_values_are_invalid():
    df = pd.DataFrame({"x": [1.0, 2.0, np.inf, -np.inf, 3.0, 4.0]})
    res = quality_scores(df, {"x": col("numeric")})
    assert issues_for(res, "x", "invalid")[0]["count"] == 2
    assert res["dimensions"]["validity"] == round(100 * 4 / 6, 1)
    json.dumps(res, allow_nan=False)


def test_quality_stage_payload_is_strict_json():
    df = _dirty()
    columns = {"id": col("id"), "status": col("categorical"), "amount": col("numeric"), "when": col("datetime")}
    res = quality_stage(df.copy(), _ctx(columns, raw=df))
    json.dumps(res.payload, allow_nan=False)
