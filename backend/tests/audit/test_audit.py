from sqlalchemy import select

from app.audit.models import AuditLog
from app.audit.service import record_audit
from app.auth.models import User


def _user(db):
    user = User(email="a@example.com", password_hash="x", full_name="A")
    db.add(user)
    db.flush()
    return user


def test_record_audit_persists(db):
    user = _user(db)
    record_audit(db, "login", user.id, "1.2.3.4", {"ua": "x"})
    db.flush()
    rows = db.scalars(select(AuditLog).where(AuditLog.user_id == user.id)).all()
    assert len(rows) == 1
    assert rows[0].action == "login"
    assert rows[0].ip == "1.2.3.4"
    assert rows[0].metadata_ == {"ua": "x"}
    assert rows[0].created_at.tzinfo is not None


def test_audit_survives_user_delete(db):
    user = _user(db)
    record_audit(db, "login", user.id, None)
    db.flush()
    db.delete(user)
    db.flush()
    db.expire_all()
    rows = db.scalars(select(AuditLog)).all()
    assert len(rows) == 1
    assert rows[0].user_id is None
