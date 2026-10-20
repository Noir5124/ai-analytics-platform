import uuid

from app.audit.models import AuditLog
from app.datasets.storage import store_encrypted
from app.auth.models import RefreshToken, User


def register(client, email="a@x.com", pw="longpassword1"):
    return client.post("/api/auth/register", json={"email": email, "password": pw, "full_name": "Ali"})


def test_register_sets_httponly_cookie(client):
    r = register(client)
    assert r.status_code == 201 and r.json()["access_token"]
    c = r.headers["set-cookie"].lower()
    assert "refresh_token=" in c and "httponly" in c and "samesite=strict" in c and "path=/api/auth" in c


def test_register_weak_password(client):
    r = register(client, pw="short")
    assert r.status_code == 400 and r.json()["code"] == "weak_password"


def test_register_duplicate_email_case_insensitive(client):
    register(client, email="Ali@X.com")
    assert register(client, email=" ali@x.com ").json()["code"] == "email_taken"


def test_login_email_case_insensitive(client):
    register(client, email="ali@x.com")
    r = client.post("/api/auth/login", json={"email": "ALI@x.com", "password": "longpassword1"})
    assert r.status_code == 200


def test_wrong_password_and_unknown_email_identical(client):
    register(client)
    a = client.post("/api/auth/login", json={"email": "a@x.com", "password": "bad"}).json()
    b = client.post("/api/auth/login", json={"email": "no@x.com", "password": "bad"}).json()
    assert a == b and a["code"] == "invalid_credentials"


def test_lockout_after_five_failures(client, disable_rate_limit):
    register(client)
    for _ in range(5):
        client.post("/api/auth/login", json={"email": "a@x.com", "password": "bad"})
    r = client.post("/api/auth/login", json={"email": "a@x.com", "password": "longpassword1"})
    assert r.status_code == 423 and r.json()["code"] == "account_locked"
    assert r.json()["details"]["locked_until"]


def test_refresh_rotates_and_reuse_revokes_family(client):
    register(client)
    old = client.cookies["refresh_token"]
    assert client.post("/api/auth/refresh").status_code == 200
    newer = client.cookies["refresh_token"]
    client.cookies.set("refresh_token", old, path="/api/auth")
    assert client.post("/api/auth/refresh").json()["code"] == "refresh_reuse"
    client.cookies.set("refresh_token", newer, path="/api/auth")  # same family -> revoked too
    assert client.post("/api/auth/refresh").status_code == 401


def test_me_requires_token(client):
    assert client.get("/api/auth/me").status_code == 401


def test_me_returns_user(client):
    tok = register(client).json()["access_token"]
    r = client.get("/api/auth/me", headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 200 and r.json()["email"] == "a@x.com"


def test_logout_revokes(client):
    register(client)
    assert client.post("/api/auth/logout").status_code == 204
    assert client.post("/api/auth/refresh").status_code == 401


def test_login_rate_limited(client):
    for _ in range(6):
        r = client.post("/api/auth/login", json={"email": "a@x.com", "password": "x"})
    assert r.status_code == 429 and r.json()["code"] == "rate_limited"


def test_audit_events_written(client, db):
    register(client)
    client.post("/api/auth/login", json={"email": "a@x.com", "password": "bad"})
    actions = [a.action for a in db.query(AuditLog).order_by(AuditLog.id)]
    assert actions == ["register", "login_failed"]


def test_delete_account_requires_password_and_cascades(client, db, tmp_data_dir):
    reg = register(client).json()
    tok, user_id = reg["access_token"], reg["user"]["id"]
    headers = {"Authorization": f"Bearer {tok}"}
    store_encrypted(uuid.UUID(user_id), b"x")
    assert (tmp_data_dir / user_id).exists()
    r = client.request("DELETE", "/api/auth/me", json={"password": "wrongpassword"}, headers=headers)
    assert r.status_code == 401 and r.json()["code"] == "invalid_credentials"
    assert db.query(User).count() == 1

    r = client.request("DELETE", "/api/auth/me", json={"password": "longpassword1"}, headers=headers)
    assert r.status_code == 204
    assert not (tmp_data_dir / user_id).exists()
    assert db.query(User).count() == 0
    assert db.query(RefreshToken).count() == 0
    assert "delete_account" in [a.action for a in db.query(AuditLog)]


def test_unknown_email_login_audited_without_email(client, db):
    client.post("/api/auth/login", json={"email": "ghost@x.com", "password": "bad"})
    log = db.query(AuditLog).filter_by(action="login_failed").one()
    assert log.user_id is None and log.metadata_ == {"reason": "unknown_email"}
    assert "ghost" not in str(log.metadata_)


def test_delete_account_wrong_password_audited_and_rate_limited(client, db):
    reg = register(client).json()
    headers = {"Authorization": f"Bearer {reg['access_token']}"}
    for _ in range(5):
        r = client.request("DELETE", "/api/auth/me", json={"password": "wrongpassword"}, headers=headers)
        assert r.status_code == 401
    logs = db.query(AuditLog).filter_by(action="login_failed").all()
    assert len(logs) == 5 and all(a.metadata_ == {"reason": "delete_account"} for a in logs)
    assert all(str(a.user_id) == reg["user"]["id"] for a in logs)
    r = client.request("DELETE", "/api/auth/me", json={"password": "longpassword1"}, headers=headers)
    assert r.status_code == 429 and db.query(User).count() == 1
