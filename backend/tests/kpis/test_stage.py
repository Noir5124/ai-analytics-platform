import json
import uuid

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
    assert set(res.payload) == {"kpis", "time_column", "granularity"}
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
