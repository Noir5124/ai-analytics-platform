from tests.conftest import sample_path
from tests.datasets.test_datasets_api import auth_headers, upload


def dataset(client, email, name="sales_retail.csv", niche="sales_retail"):
    h = auth_headers(client, email)
    r = upload(client, h, sample_path(name), niche)
    assert r.status_code == 201
    return h, r.json()["id"]


def run(client, h, ds, features, options=None):
    """Create a run (executed inline by the `inline_runs` fixture) and return its id."""
    r = client.post("/api/runs", json={"dataset_id": ds, "features": features, "options": options or {}}, headers=h)
    assert r.status_code == 201, r.text
    rid = r.json()["id"]
    assert client.get(f"/api/runs/{rid}", headers=h).json()["status"] in ("done", "partial")
    return rid


def simulate(client, h, rid, inputs):
    return client.post(f"/api/runs/{rid}/whatif/simulate", json={"inputs": inputs}, headers=h)
