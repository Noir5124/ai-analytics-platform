def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json() == {"status": "ok"}


def test_security_headers(client):
    h = client.get("/api/health").headers
    assert h["x-frame-options"] == "DENY"
    assert h["x-content-type-options"] == "nosniff"


def test_unknown_route_uses_error_shape(client):
    body = client.get("/api/nope").json()
    assert set(body) == {"code", "message", "details"}


def test_app_error_shape(client_with_raising_route):
    r = client_with_raising_route.get("/raise")
    assert r.status_code == 418 and r.json()["code"] == "boom"


def test_run_workers_must_be_positive(monkeypatch):
    import pytest
    from pydantic import ValidationError

    from app.core.config import Settings

    monkeypatch.setenv("RUN_WORKERS", "0")
    with pytest.raises(ValidationError):
        Settings()
