import pytest

from app.datasets.reader import read_dataframe
from app.models.targets import KPI_TARGET_ROLES, suggest_targets, target_task
from app.pipeline.profile import profile_dataframe
from app.pipeline.usage import column_usage
from tests.conftest import sample_path
from tests.datasets.test_datasets_api import auth_headers
from tests.runs.helpers import make_dataset


def col(type_, role=None, unique=50, usage=None):
    return {"type": type_, "role": role, "unique_count": unique, "usage": usage or column_usage(type_, role)}


def test_ranking_kpi_roles_then_numeric_then_classes():
    columns = {
        "id": col("id", "order_id", 1000),
        "note": col("text"),
        "when": col("datetime", "date"),
        "region": col("categorical", "region", 4),
        "score": col("numeric", None, 90),
        "qty": col("numeric", "quantity", 30),
        "rev": col("numeric", "revenue", 500),
        "late": col("boolean", "late_flag", 2),
        "tier": col("categorical", None, 3),
        "const": col("numeric", None, 1),
        "many": col("categorical", None, 25),
    }
    out = suggest_targets(columns)
    assert [t["column"] for t in out] == ["rev", "late", "qty", "score", "region", "tier"]
    assert {t["column"]: t["task"] for t in out}["late"] == "classification"
    assert out[0]["task"] == "regression" and out[0]["role"] == "revenue"
    assert "key outcome" in out[0]["reason"]


def test_excluded_usage_never_suggested():
    assert target_task(col("numeric", None, 50, usage="excluded")) is None
    assert target_task(col("categorical", None, 21)) is None
    assert target_task(col("categorical", None, 20)) == "classification"


@pytest.mark.parametrize("niche", ["sales_retail", "delivery_logistics", "hr_employee", "supply_chain"])
def test_samples_suggest_kpi_roles_first(niche):
    df = read_dataframe(sample_path(f"{niche}.csv").read_bytes(), "csv")
    columns = profile_dataframe(df, [niche])["columns"]
    out = suggest_targets(columns)
    assert out
    kpi = [t["role"] in KPI_TARGET_ROLES for t in out]
    assert kpi == sorted(kpi, reverse=True)  # KPI roles form a leading block
    assert not {t["column"] for t in out} & {n for n, c in columns.items() if c["type"] in ("id", "text", "datetime")}


def test_targets_endpoint_owner_scoped(client, tmp_data_dir):
    h, ds = make_dataset(client)
    r = client.get(f"/api/datasets/{ds}/targets", headers=h)
    assert r.status_code == 200 and r.json()
    assert set(r.json()[0]) == {"column", "task", "role", "reason"}
    other = auth_headers(client, "b@x.com")
    assert client.get(f"/api/datasets/{ds}/targets", headers=other).status_code == 404
    assert client.get("/api/datasets/not-a-uuid/targets", headers=h).status_code == 404
