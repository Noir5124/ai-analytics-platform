from tests.runs.helpers import make_dataset


def _run(client, h, ds, features):
    r = client.post("/api/runs", json={"dataset_id": ds, "features": features}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def test_only_selected_stages_run(client, tmp_data_dir, inline_runs):
    h, ds = make_dataset(client)
    created = _run(client, h, ds, ["kpis"])
    assert [s["module"] for s in created["stages"]] == ["cleaning", "quality", "kpis"]
    run = client.get(f"/api/runs/{created['id']}", headers=h).json()
    assert run["status"] == "done" and [s["module"] for s in run["stages"]] == ["cleaning", "quality", "kpis"]
    assert all(s["status"] == "done" for s in run["stages"])
    results = client.get(f"/api/runs/{run['id']}/results", headers=h).json()
    assert set(results) == {"cleaning", "quality", "kpis"}
    assert results["kpis"]["time_column"] == "order_date"
    assert any(k["id"] == "total_revenue" and k["status"] == "ok" for k in results["kpis"]["kpis"])


def test_kpis_not_run_when_not_selected(client, tmp_data_dir, inline_runs):
    h, ds = make_dataset(client)
    created = _run(client, h, ds, ["data_quality"])
    assert [s["module"] for s in created["stages"]] == ["cleaning", "quality"]
    run = client.get(f"/api/runs/{created['id']}", headers=h).json()
    assert [s["module"] for s in run["stages"]] == ["cleaning", "quality"]
    assert set(client.get(f"/api/runs/{run['id']}/results", headers=h).json()) == {"cleaning", "quality"}
