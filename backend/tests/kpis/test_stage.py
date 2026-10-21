import json
import uuid

import pandas as pd

from app.kpis.stage import kpis_stage
from app.pipeline import stages
from app.pipeline.stages import StageContext
from tests.kpis.test_engine import finance_frame


def _ctx(columns):
    return StageContext(columns=columns, niches=["finance"], run_id=uuid.uuid4())


def test_stage_payload_shape():
    df, columns = finance_frame(n=200)
    res = kpis_stage(df, _ctx(columns))
    assert res.df is None
    assert set(res.payload) == {"kpis", "time_column", "granularity", "excluded_dates"}
    assert res.payload["time_column"] == "day" and res.payload["granularity"] == "month"
    assert {k["id"] for k in res.payload["kpis"]} >= {"total_revenue", "row_count"}
    json.dumps(res.payload, allow_nan=False)


def test_stage_without_dates():
    df, columns = finance_frame(with_date=False)
    res = kpis_stage(df, _ctx(columns))
    assert res.payload["time_column"] is None and res.payload["granularity"] is None


def test_stage_registered_for_kpis_feature():
    assert ("kpis", "kpis") in [(s[0], s[3]) for s in stages.PIPELINE]
    assert [s[0] for s in stages.PIPELINE][:3] == ["cleaning", "quality", "kpis"]


def test_stage_reports_ignored_dates_and_keeps_the_axis():
    df, columns = finance_frame(n=200)
    df.loc[[0, 1, 2], "day"] = pd.Timestamp("2031-05-01")
    res = kpis_stage(df, _ctx(columns))
    assert res.payload["excluded_dates"] == 3 and res.payload["granularity"] == "month"
    assert kpis_stage(*finance_frame(n=200)[:1], _ctx(finance_frame(n=200)[1])).payload["excluded_dates"] == 0


def test_stage_warns_when_cleaning_failed():
    df, columns = finance_frame()
    ctx = _ctx(columns)
    assert kpis_stage(df, ctx).warnings == []
    ctx.warnings_from["cleaning"] = "boom"
    assert kpis_stage(df, ctx).warnings == ["cleaning failed — computed on raw data"]


def test_stage_passes_cleaning_impute_counts():
    df, columns = finance_frame()
    ctx = _ctx(columns)
    ctx.impute_counts = {"expense": 4}
    k = {k["id"]: k for k in kpis_stage(df, ctx).payload["kpis"]}
    assert k["total_cost"]["imputed_values"] == 4


def _stage_on(raw, niches):
    from app.pipeline.clean import clean_dataframe
    from app.pipeline.profile import profile_dataframe
    columns = profile_dataframe(raw, niches)["columns"]
    cleaned, _ = clean_dataframe(raw, columns)
    return kpis_stage(cleaned, StageContext(columns=columns, niches=niches, run_id=uuid.uuid4())).payload


def test_hr_sample_with_only_hire_date_has_no_time_axis():
    from app.datasets.reader import read_dataframe
    from app.pipeline.capabilities import compute_capabilities
    from app.pipeline.profile import profile_dataframe
    from tests.conftest import sample_path
    raw = read_dataframe(sample_path("hr_employee.csv").read_bytes(), "csv")
    columns = profile_dataframe(raw, ["hr_employee"])["columns"]
    assert columns["hire_date"]["role"] == "hire_date"
    assert compute_capabilities(columns, len(raw))["has_time_axis"] is False
    payload = _stage_on(raw, ["hr_employee"])
    assert payload["time_column"] is None
    ok = [k for k in payload["kpis"] if k["status"] == "ok"]
    assert ok and not any({"delta", "sparkline", "period_labels"} & set(k) for k in ok)


def test_supply_chain_fixture_with_far_future_dates_stays_monthly():
    from app.datasets.reader import read_dataframe
    from tests.conftest import FIXTURES
    raw = read_dataframe((FIXTURES / "supply_chain_orders_sample.csv").read_bytes(), "csv")
    baseline = _stage_on(raw, ["supply_chain", "sales_retail"])
    raw.loc[raw.index[:3], "order_date"] = "2031-05-01"
    payload = _stage_on(raw, ["supply_chain", "sales_retail"])
    assert payload["granularity"] == baseline["granularity"] == "month"
    assert payload["excluded_dates"] == 3 and baseline["excluded_dates"] == 0
    assert any("delta" in k for k in payload["kpis"] if k["status"] == "ok")
