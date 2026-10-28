from app.simulate.cache import whatif_cache
from tests.simulate.helpers import dataset, run


def _setup(client):
    whatif_cache.clear()
    h, ds = dataset(client, "sc@x.com")
    return h, run(client, h, ds, ["kpis", "whatif"])


def _url(rid, tail=""):
    return f"/api/runs/{rid}/whatif/scenarios{tail}"


def test_scenarios_crud(client, tmp_data_dir, inline_runs):
    h, rid = _setup(client)
    assert client.get(_url(rid), headers=h).json() == []
    r = client.post(_url(rid), json={"name": "Costs up", "inputs": {"cost": 10}}, headers=h)
    assert r.status_code == 201
    s = r.json()
    assert s["name"] == "Costs up" and s["inputs"] == {"cost": 10}
    assert s["outputs"]["output"]["kpis"] and set(s["outputs"]) == {"output", "baseline_output", "delta"}
    assert [x["id"] for x in client.get(_url(rid), headers=h).json()] == [s["id"]]
    assert client.delete(_url(rid, "/" + s["id"]), headers=h).status_code == 204
    assert client.get(_url(rid), headers=h).json() == []
    assert client.delete(_url(rid, "/" + s["id"]), headers=h).status_code == 404
    assert client.delete(_url(rid, "/bad"), headers=h).status_code == 404


def test_scenario_inputs_validated_and_name_required(client, tmp_data_dir, inline_runs):
    h, rid = _setup(client)
    assert client.post(_url(rid), json={"name": "x", "inputs": {"cost": 99}}, headers=h).json()["code"] == "out_of_range"
    assert client.post(_url(rid), json={"name": "", "inputs": {}}, headers=h).status_code == 422
    assert client.post(_url(rid), json={"name": "x" * 61, "inputs": {}}, headers=h).status_code == 422
    assert client.post(_url(rid), json={"name": "x" * 60, "inputs": {}}, headers=h).status_code == 201


def test_scenario_stores_validated_inputs(client, tmp_data_dir, inline_runs):
    h, rid = _setup(client)
    s = client.post(_url(rid), json={"name": "a", "inputs": {"cost": 10}}, headers=h).json()
    assert s["inputs"] == {"cost": 10.0}


def test_too_many_inputs_code(client, tmp_data_dir, inline_runs):
    from tests.simulate.helpers import simulate
    h, rid = _setup(client)
    r = simulate(client, h, rid, {f"c{i}": 1 for i in range(51)})
    assert r.status_code == 400 and r.json()["code"] == "too_many_inputs"


def test_scenario_limit_20(client, tmp_data_dir, inline_runs):
    h, rid = _setup(client)
    for i in range(20):
        assert client.post(_url(rid), json={"name": f"s{i}", "inputs": {"cost": 5}}, headers=h).status_code == 201
    r = client.post(_url(rid), json={"name": "21", "inputs": {}}, headers=h)
    assert r.status_code == 400 and r.json()["code"] == "too_many_scenarios"


def test_scenarios_owner_scoped_and_cascade(client, tmp_data_dir, inline_runs):
    h, rid = _setup(client)
    s = client.post(_url(rid), json={"name": "a", "inputs": {}}, headers=h).json()
    other, _ = dataset(client, "o@x.com")
    assert client.delete(_url(rid, "/" + s["id"]), headers=other).status_code == 404
    assert len(client.get(_url(rid), headers=h).json()) == 1
    ds_id = client.get(f"/api/runs/{rid}", headers=h).json()["dataset_id"]
    assert client.delete(f"/api/datasets/{ds_id}", headers=h).status_code in (200, 204)
    assert client.get(_url(rid), headers=h).status_code == 404
