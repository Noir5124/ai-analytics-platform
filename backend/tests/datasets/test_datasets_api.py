import uuid

from starlette.datastructures import UploadFile

from app.audit.models import AuditLog
from app.datasets.models import DatasetProfile
from tests.conftest import fixture_bytes, sample_path


def auth_headers(client, email):
    r = client.post(
        "/api/auth/register", json={"email": email, "password": "longpassword1", "full_name": "Test"}
    )
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def upload(client, headers, path, niche, name=None):
    """`niche` is a single id (legacy `niche` field) or a list (repeated `niches` field)."""
    data = path.read_bytes() if hasattr(path, "read_bytes") else path
    form = {"niches": niche} if isinstance(niche, list) else {"niche": niche}
    return client.post(
        "/api/datasets",
        headers=headers,
        data=form,
        files={"file": (name or getattr(path, "name", "data.csv"), data, "application/octet-stream")},
    )


def _sample(client, h, name="sales_retail"):
    return upload(client, h, sample_path(f"{name}.csv"), name)


def test_upload_profiles_dataset(client, tmp_data_dir):
    h = auth_headers(client, "a@x.com")
    r = upload(client, h, sample_path("delivery_logistics.csv"), "delivery_logistics")
    assert r.status_code == 201
    body = r.json()
    cols = body["profile"]["columns"]
    assert any(c["role"] == "delivery_time" for c in cols.values())
    assert body["original_name"] == "delivery_logistics.csv" and body["row_count"] > 0
    assert "stored_path" not in body and "file_hash" not in body
    assert len(list(tmp_data_dir.rglob("*.bin"))) == 1


def test_upload_audited_without_contents(client, db, tmp_data_dir):
    r = _sample(client, auth_headers(client, "a@x.com"))
    log = db.query(AuditLog).filter_by(action="upload").one()
    assert log.metadata_["dataset_id"] == r.json()["id"] and log.metadata_["size_bytes"] > 0
    assert set(log.metadata_) == {"dataset_id", "size_bytes"}


def test_duplicate_content_allowed(client, tmp_data_dir):
    h = auth_headers(client, "a@x.com")
    assert _sample(client, h).status_code == 201 and _sample(client, h).status_code == 201
    assert len(client.get("/api/datasets", headers=h).json()) == 2


def test_requires_auth(client):
    assert client.get("/api/datasets").status_code == 401
    r = client.post("/api/datasets", data={"niche": "other"}, files={"file": ("a.csv", b"a\n1")})
    assert r.status_code == 401


def test_list_newest_first_without_profile(client, tmp_data_dir):
    h = auth_headers(client, "a@x.com")
    first = _sample(client, h).json()["id"]
    second = _sample(client, h, "finance").json()["id"]
    items = client.get("/api/datasets", headers=h).json()
    assert [i["id"] for i in items] == [second, first]
    assert all(i["profile"] is None for i in items)


def test_other_user_gets_404_everywhere(client, tmp_data_dir):
    ds = _sample(client, auth_headers(client, "a@x.com")).json()["id"]
    hb = auth_headers(client, "b@x.com")
    for method, url in [
        ("get", f"/api/datasets/{ds}"),
        ("get", f"/api/datasets/{ds}/preview"),
        ("patch", f"/api/datasets/{ds}/roles"),
        ("delete", f"/api/datasets/{ds}"),
    ]:
        r = client.request(method.upper(), url, headers=hb, json={"overrides": {}})
        assert r.status_code == 404 and r.json()["code"] == "not_found"
    assert client.get("/api/datasets", headers=hb).json() == []


def test_unknown_and_malformed_ids_404(client, tmp_data_dir):
    h = auth_headers(client, "a@x.com")
    for ident in (str(uuid.uuid4()), "not-a-uuid"):
        r = client.get(f"/api/datasets/{ident}", headers=h)
        assert r.status_code == 404 and r.json()["code"] == "not_found"


def test_get_returns_profile(client, tmp_data_dir):
    h = auth_headers(client, "a@x.com")
    ds = _sample(client, h).json()
    body = client.get(f"/api/datasets/{ds['id']}", headers=h).json()
    assert body["profile"]["columns"] and "has_datetime" in body["profile"]["capabilities"]


def test_preview_limited_to_20_rows(client, tmp_data_dir):
    h = auth_headers(client, "a@x.com")
    ds = _sample(client, h).json()
    p = client.get(f"/api/datasets/{ds['id']}/preview", headers=h).json()
    assert len(p["rows"]) == 20 and len(p["columns"]) == ds["col_count"]
    assert all(v is None or isinstance(v, str) for row in p["rows"] for v in row)


def test_preview_missing_file_is_file_unavailable(client, tmp_data_dir):
    h = auth_headers(client, "a@x.com")
    ds_id = _sample(client, h).json()["id"]
    for f in tmp_data_dir.rglob("*.bin"):
        f.unlink()
    r = client.get(f"/api/datasets/{ds_id}/preview", headers=h)
    assert r.status_code == 500 and r.json()["code"] == "file_unavailable"


def test_preview_corrupt_file_is_file_unavailable(client, tmp_data_dir):
    h = auth_headers(client, "a@x.com")
    ds_id = _sample(client, h).json()["id"]
    for f in tmp_data_dir.rglob("*.bin"):
        f.write_bytes(b"garbage")
    r = client.get(f"/api/datasets/{ds_id}/preview", headers=h)
    assert r.status_code == 500 and r.json()["code"] == "file_unavailable"
    assert "garbage" not in r.text


def test_role_override_applies_and_recomputes(client, db, tmp_data_dir):
    h = auth_headers(client, "a@x.com")
    ds = _sample(client, h).json()
    col = next(n for n, c in ds["profile"]["columns"].items() if c["type"] == "numeric" and c["role"] != "discount")
    url = f"/api/datasets/{ds['id']}/roles"
    r = client.patch(url, headers=h, json={"overrides": {col: "discount"}})
    assert r.status_code == 200
    c = r.json()["profile"]["columns"][col]
    assert c["role"] == "discount" and c["confidence"] == 1.0 and c["source"] == "user"
    assert r.json()["profile"]["capabilities"].keys() == ds["profile"]["capabilities"].keys()
    got = client.get(f"/api/datasets/{ds['id']}", headers=h).json()
    assert got["profile"]["columns"][col]["role"] == "discount"
    stored = db.get(DatasetProfile, uuid.UUID(ds["id"]))
    assert stored.role_overrides == {col: "discount", "discount": None} and stored.columns[col]["role"] != "discount"

    # null explicitly unmaps the column; re-picking the detected role reverts
    r = client.patch(url, headers=h, json={"overrides": {col: None}})
    c = r.json()["profile"]["columns"][col]
    assert c["role"] is None and c["confidence"] == 1.0 and c["source"] == "user"
    got = client.get(f"/api/datasets/{ds['id']}", headers=h).json()
    assert got["profile"]["columns"][col] == c
    assert got["profile"]["capabilities"].keys() == ds["profile"]["capabilities"].keys()
    assert db.get(DatasetProfile, uuid.UUID(ds["id"])).role_overrides == {col: None, "discount": None}


def test_unknown_role_and_column_rejected(client, tmp_data_dir):
    h = auth_headers(client, "a@x.com")
    ds = _sample(client, h).json()
    col = next(iter(ds["profile"]["columns"]))
    url = f"/api/datasets/{ds['id']}/roles"
    r = client.patch(url, headers=h, json={"overrides": {col: "nonsense"}})
    assert r.status_code == 400 and r.json()["code"] == "unknown_role"
    r = client.patch(url, headers=h, json={"overrides": {"nope": "revenue"}})
    assert r.status_code == 400 and r.json()["code"] == "unknown_column"


def test_oversize_streamed_upload_rejected(client, tmp_data_dir, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "MAX_UPLOAD_MB", 1)
    h = auth_headers(client, "a@x.com")
    reads = []
    original = UploadFile.read

    async def counting_read(self, size=-1):
        data = await original(self, size)
        reads.append(len(data))
        return data

    monkeypatch.setattr(UploadFile, "read", counting_read)
    big = b"a,b\n" + b"1,2\n" * (3 * 1024 * 1024 // 8)  # 1.5 MB: over the cap, under the middleware slack
    r = upload(client, h, big, "other", name="big.csv")
    assert r.status_code == 413 and r.json()["code"] == "file_too_large"
    assert len(reads) == 2  # first 1 MB chunk, then the chunk that crossed the limit; nothing more
    assert list(tmp_data_dir.rglob("*.bin")) == []


def test_unknown_niche_rejected(client, tmp_data_dir):
    r = upload(client, auth_headers(client, "a@x.com"), sample_path("finance.csv"), "nonsense")
    assert r.status_code == 400 and r.json()["code"] == "invalid_niches"


def test_invalid_niches_rejected(client, tmp_data_dir):
    h = auth_headers(client, "a@x.com")
    four = ["finance", "marketing", "hr_employee", "sales_retail"]
    r = upload(client, h, sample_path("finance.csv"), four)
    assert r.status_code == 400 and r.json()["code"] == "invalid_niches"
    r = client.post("/api/datasets", headers=h, files={"file": ("a.csv", b"a\n1", "text/csv")})
    assert r.status_code == 400 and r.json()["code"] == "invalid_niches"
    assert list(tmp_data_dir.rglob("*.bin")) == []


def test_legacy_single_niche_field_accepted(client, tmp_data_dir):
    r = upload(client, auth_headers(client, "a@x.com"), sample_path("finance.csv"), "finance")
    assert r.status_code == 201 and r.json()["niches"] == ["finance"] and "niche" not in r.json()


_FINANCE_ONLY_CSV = b"trip_id,ebitda\n" + b"".join(f"T{i},{i * 10.5}\n".encode() for i in range(40))


def test_upload_multiple_niches(client, tmp_data_dir):
    h = auth_headers(client, "a@x.com")
    solo = upload(client, h, _FINANCE_ONLY_CSV, ["delivery_logistics"], name="m.csv").json()
    assert solo["profile"]["columns"]["ebitda"]["role"] != "profit"
    r = upload(client, h, _FINANCE_ONLY_CSV, ["delivery_logistics", "finance"], name="m.csv")
    assert r.status_code == 201
    body = r.json()
    assert body["niches"] == ["delivery_logistics", "finance"]
    assert body["profile"]["columns"]["ebitda"]["role"] == "profit"
    assert client.get(f"/api/datasets/{body['id']}", headers=h).json()["niches"] == ["delivery_logistics", "finance"]


def test_bad_extension_and_content_rejected(client, tmp_data_dir):
    h = auth_headers(client, "a@x.com")
    assert upload(client, h, b"x", "other", name="a.exe").json()["code"] == "unsupported_type"
    r = upload(client, h, fixture_bytes("fake.xlsx"), "other", name="a.xlsx")
    assert r.json()["code"] == "content_mismatch"
    assert list(tmp_data_dir.rglob("*.bin")) == []


def test_delete_removes_file(client, db, tmp_data_dir):
    h = auth_headers(client, "a@x.com")
    ds_id = _sample(client, h).json()["id"]
    assert len(list(tmp_data_dir.rglob("*.bin"))) == 1
    assert client.delete(f"/api/datasets/{ds_id}", headers=h).status_code == 204
    assert list(tmp_data_dir.rglob("*.bin")) == []
    assert client.get(f"/api/datasets/{ds_id}", headers=h).status_code == 404
    assert db.query(DatasetProfile).count() == 0
    assert db.query(AuditLog).filter_by(action="delete").count() == 1


def test_delete_all_only_own(client, db, tmp_data_dir):
    ha, hb = auth_headers(client, "a@x.com"), auth_headers(client, "b@x.com")
    _sample(client, ha)
    _sample(client, ha, "finance")
    other = _sample(client, hb).json()["id"]
    assert client.delete("/api/datasets", headers=ha).status_code == 204
    assert client.get("/api/datasets", headers=ha).json() == []
    assert [d["id"] for d in client.get("/api/datasets", headers=hb).json()] == [other]
    assert len(list(tmp_data_dir.rglob("*.bin"))) == 1
    assert db.query(AuditLog).filter_by(action="delete_all").count() == 1


def _roles_of(ds_json):
    return {n: c["role"] for n, c in ds_json["profile"]["columns"].items()}


def test_override_unmaps_other_column_holding_the_role(client, db, tmp_data_dir):
    h = auth_headers(client, "a@x.com")
    ds = _sample(client, h).json()
    roles = _roles_of(ds)
    assert roles["revenue"] == "revenue" and roles["cost"] == "cost"
    url = f"/api/datasets/{ds['id']}/roles"
    r = client.patch(url, headers=h, json={"overrides": {"cost": "revenue"}})
    assert r.status_code == 200
    after = _roles_of(r.json())
    assert after["cost"] == "revenue" and after["revenue"] is None
    assert list(after.values()).count("revenue") == 1
    assert db.get(DatasetProfile, uuid.UUID(ds["id"])).role_overrides == {"cost": "revenue", "revenue": None}
    assert _roles_of(client.get(f"/api/datasets/{ds['id']}", headers=h).json()) == after


def test_override_unmaps_previous_user_assigned_column(client, tmp_data_dir):
    h = auth_headers(client, "a@x.com")
    ds = _sample(client, h).json()
    url = f"/api/datasets/{ds['id']}/roles"
    client.patch(url, headers=h, json={"overrides": {"cost": "discount"}})
    r = client.patch(url, headers=h, json={"overrides": {"price": "discount"}})
    after = _roles_of(r.json())
    assert after["price"] == "discount" and after["cost"] is None
    assert list(after.values()).count("discount") == 1


def test_role_type_mismatch_rejected(client, db, tmp_data_dir):
    h = auth_headers(client, "a@x.com")
    ds = _sample(client, h).json()
    r = client.patch(f"/api/datasets/{ds['id']}/roles", headers=h, json={"overrides": {"region": "revenue"}})
    assert r.status_code == 400 and r.json()["code"] == "role_type_mismatch"
    assert r.json()["details"] == {
        "column": "region", "role": "revenue", "expected_type": "numeric", "actual_type": "categorical",
    }
    assert db.get(DatasetProfile, uuid.UUID(ds["id"])).role_overrides == {}


def test_multi_role_override_keeps_other_holders(client, db, tmp_data_dir):
    h = auth_headers(client, "a@x.com")
    ds = _sample(client, h).json()
    roles = _roles_of(ds)
    holder = next(n for n, r in roles.items() if r == "cost")
    third = next(n for n, c in ds["profile"]["columns"].items() if c["type"] == "numeric" and c["role"] != "cost")
    url = f"/api/datasets/{ds['id']}/roles"
    # make a second cost holder first, then a third
    second = next(
        n for n, c in ds["profile"]["columns"].items() if c["type"] == "numeric" and c["role"] != "cost" and n != third
    )
    for col in (second, third):
        r = client.patch(url, headers=h, json={"overrides": {col: "cost"}})
        assert r.status_code == 200
    after = _roles_of(r.json())
    assert after[holder] == "cost" and after[second] == "cost" and after[third] == "cost"
    assert list(after.values()).count("cost") == 3
    assert holder not in db.get(DatasetProfile, uuid.UUID(ds["id"])).role_overrides


def test_effective_usage_follows_override(client, tmp_data_dir):
    h = auth_headers(client, "a@x.com")
    ds = _sample(client, h).json()
    col = "revenue"
    assert ds["profile"]["columns"][col]["usage"] == "kpi_role"
    r = client.patch(f"/api/datasets/{ds['id']}/roles", headers=h, json={"overrides": {col: None}})
    assert r.json()["profile"]["columns"][col]["usage"] == "measure"
    got = client.get(f"/api/datasets/{ds['id']}", headers=h).json()
    assert got["profile"]["columns"][col]["usage"] == "measure"


def test_effective_usage_for_legacy_profile_without_usage(db):
    from app.datasets.models import effective_columns

    legacy = DatasetProfile(
        dataset_id=uuid.uuid4(),
        columns={
            "a": {"type": "numeric", "role": "revenue", "confidence": 0.9},
            "b": {"type": "categorical", "role": None, "confidence": 0.0},
            "c": {"type": "id", "role": None, "confidence": 0.0},
        },
        role_overrides={"b": "city"},
        capabilities={},
    )
    usage = {n: c["usage"] for n, c in effective_columns(legacy).items()}
    assert usage == {"a": "kpi_role", "b": "kpi_role", "c": "excluded"}


def test_multi_role_onto_column_holding_a_single_role_moves_it(client, tmp_data_dir):
    h = auth_headers(client, "a@x.com")
    ds = _sample(client, h).json()
    before = _roles_of(ds)
    assert before["revenue"] == "revenue" and before["cost"] == "cost"
    r = client.patch(f"/api/datasets/{ds['id']}/roles", headers=h, json={"overrides": {"revenue": "cost"}})
    assert r.status_code == 200
    after = _roles_of(r.json())
    assert after["revenue"] == "cost" and after["cost"] == "cost"  # cost is multi: both columns hold it
    assert "revenue" not in after.values()  # the single-role revenue is now unheld, not duplicated


def test_other_niche_cannot_be_combined(client, tmp_data_dir):
    h = auth_headers(client, "a@x.com")
    for niches in (["other", "finance"], ["finance", "other"]):
        r = upload(client, h, sample_path("finance.csv"), niches)
        assert r.status_code == 400 and r.json()["code"] == "invalid_niches"
    assert list(tmp_data_dir.rglob("*.bin")) == []
    assert upload(client, h, sample_path("finance.csv"), ["other"]).status_code == 201


def test_forecast_metrics_lists_mapped_kpis_and_additive_columns(client, tmp_data_dir):
    h = auth_headers(client, "a@x.com")
    ds = _sample(client, h).json()
    url = f"/api/datasets/{ds['id']}/forecast-metrics"
    body = client.get(url, headers=h).json()
    values = [m["value"] for m in body["metrics"]]
    assert "total_revenue" in values and "revenue" in values  # a KPI and an additive measure column
    assert all(m["label"] for m in body["metrics"]) and len(values) == len(set(values))
    assert body["granularity"] in ("week", "month", "quarter")
    # unmapping revenue (explicit "no role") removes what needs it
    client.patch(f"/api/datasets/{ds['id']}/roles", headers=h, json={"overrides": {"revenue": None}})
    after = [m["value"] for m in client.get(url, headers=h).json()["metrics"]]
    assert "total_revenue" not in after and "revenue" not in after


def test_forecast_metrics_is_owner_scoped(client, tmp_data_dir):
    ds = _sample(client, auth_headers(client, "a@x.com")).json()["id"]
    r = client.get(f"/api/datasets/{ds}/forecast-metrics", headers=auth_headers(client, "b@x.com"))
    assert r.status_code == 404 and r.json()["code"] == "not_found"
