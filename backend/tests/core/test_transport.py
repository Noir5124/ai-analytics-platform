import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.audit.models import AuditLog
from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.main import create_app

VALID_KEY = "v_XLnyka6D2pVzrz2T1sOLRRe9LhIx6j3ADUyko0Zlw="
VALID_JWT = "x" * 40


def _settings(**overrides):
    values = {"DATABASE_URL": "postgresql://x", "JWT_SECRET": VALID_JWT, "FILE_ENCRYPTION_KEY": VALID_KEY}
    return Settings(**{**values, **overrides})


def test_valid_secrets_accepted():
    assert _settings().JWT_SECRET == VALID_JWT


@pytest.mark.parametrize("secret", ["short", "change-me" + "x" * 40, ""])
def test_weak_jwt_secret_rejected(secret):
    with pytest.raises(ValidationError):
        _settings(JWT_SECRET=secret)


@pytest.mark.parametrize("key", ["change-me", "", "not-base64!!"])
def test_invalid_encryption_key_rejected(key):
    with pytest.raises(ValidationError):
        _settings(FILE_ENCRYPTION_KEY=key)


@pytest.fixture
def proxied_client(db, monkeypatch):
    monkeypatch.setattr(get_settings(), "TRUST_PROXY_HEADERS", True)
    app = create_app(use_lifespan=False)
    app.dependency_overrides[get_db] = lambda: db
    with TestClient(app, base_url="https://testserver") as c:
        yield c


def _login(client, ip, email="nobody@x.com"):
    return client.post(
        "/api/auth/login", json={"email": email, "password": "bad"}, headers={"X-Forwarded-For": ip}
    )


def test_forwarded_ips_get_separate_rate_limit_budgets(proxied_client):
    for _ in range(5):
        assert _login(proxied_client, "10.0.0.1").status_code == 401
    assert _login(proxied_client, "10.0.0.1").status_code == 429
    assert _login(proxied_client, "10.0.0.2").status_code == 401


def test_forwarded_ip_recorded_in_audit(proxied_client, db):
    proxied_client.post(
        "/api/auth/register",
        json={"email": "a@x.com", "password": "longpassword1", "full_name": "A"},
        headers={"X-Forwarded-For": "203.0.113.9"},
    )
    assert db.query(AuditLog).filter_by(action="register").one().ip == "203.0.113.9"


def test_forwarded_header_ignored_when_not_trusted(db, monkeypatch):
    monkeypatch.setattr(get_settings(), "TRUST_PROXY_HEADERS", False)
    app = create_app(use_lifespan=False)
    app.dependency_overrides[get_db] = lambda: db
    client = TestClient(app, base_url="https://testserver")
    for _ in range(5):
        assert _login(client, "10.0.0.1").status_code == 401
    assert _login(client, "10.0.0.2").status_code == 429  # same client, header spoofing does not help


def test_oversize_content_length_rejected_before_auth(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "MAX_UPLOAD_MB", 1)
    r = client.post("/api/datasets", content=b"x", headers={"Content-Length": str(3 * 1024 * 1024)})
    assert r.status_code == 413 and r.json() == {
        "code": "file_too_large",
        "message": "File exceeds the 1 MB limit.",
        "details": None,
    }


def test_oversize_chunked_body_rejected_before_auth(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "MAX_UPLOAD_MB", 1)

    def body():
        yield b'--x\r\nContent-Disposition: form-data; name="file"; filename="a.csv"\r\n\r\n'
        for _ in range(3):
            yield b"a" * (1024 * 1024)
        yield b"\r\n--x--\r\n"


    r = client.post(  # no Content-Length: streamed
        "/api/datasets", content=body(), headers={"Content-Type": "multipart/form-data; boundary=x"}
    )
    assert r.status_code == 413 and r.json()["code"] == "file_too_large"


def test_small_upload_still_reaches_auth(client):
    r = client.post("/api/datasets", data={"niche": "other"}, files={"file": ("a.csv", b"a\n1")})
    assert r.status_code == 401
