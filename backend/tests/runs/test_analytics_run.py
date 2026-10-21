import json

from tests.conftest import FIXTURES
from tests.datasets.test_datasets_api import auth_headers, upload

ALL = ["data_quality", "kpis", "distributions", "correlations", "segments", "trends", "top_bottom"]


def test_all_features_on_supply_chain_fixture(client, tmp_data_dir, inline_runs):
    h = auth_headers(client, "sc@x.com")
    r = upload(client, h, FIXTURES / "supply_chain_orders_sample.csv", ["supply_chain", "sales_retail"])
    assert r.status_code == 201, r.text
    created = client.post("/api/runs", json={"dataset_id": r.json()["id"], "features": ALL}, headers=h)
    assert created.status_code == 201, created.text
    run = client.get(f"/api/runs/{created.json()['id']}", headers=h).json()
    assert run["status"] == "done", run
    assert [s["module"] for s in run["stages"]] == ["cleaning", "quality", "kpis", "distributions", "correlations",
                                                    "segments", "trends", "top_bottom"]
    results = client.get(f"/api/runs/{run['id']}/results", headers=h).json()
    assert set(results) == {s["module"] for s in run["stages"]}
    for module in ("distributions", "correlations", "segments", "trends", "top_bottom"):
        assert results[module]["charts"], module
    assert len(json.dumps(results)) < 1_000_000
