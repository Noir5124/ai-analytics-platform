import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.audit import actions
from app.audit.service import record_audit
from app.auth.models import RefreshToken, User
from app.auth.passwords import hash_password, validate_password_policy, verify_password
from app.auth.tokens import create_access_token, hash_token, new_refresh_token
from app.core.config import get_settings
from app.core.errors import AppError

MAX_FAILED_LOGINS = 5
LOCK_MINUTES = 15

# Verified against for unknown emails so response time does not reveal account existence.
_DUMMY_HASH = hash_password("dummy-password-for-timing")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _invalid_credentials() -> AppError:
    return AppError("invalid_credentials", "Invalid email or password.", 401)


def issue_refresh_token(
    db: Session, user_id: uuid.UUID, family_id: uuid.UUID, ip: str | None, user_agent: str | None
) -> str:
    raw, hashed = new_refresh_token()
    db.add(
        RefreshToken(
            user_id=user_id,
            token_hash=hashed,
            family_id=family_id,
            expires_at=_now() + timedelta(days=get_settings().REFRESH_TOKEN_DAYS),
            user_agent=(user_agent or "")[:512] or None,
            ip=ip,
        )
    )
    return raw


def register_user(
    db: Session, email: str, password: str, full_name: str, ip: str | None, user_agent: str | None
) -> tuple[User, str, str]:
    validate_password_policy(password)
    if db.scalar(select(User.id).where(User.email == email)) is not None:
        raise AppError("email_taken", "An account with this email already exists.", 409)
    user = User(email=email, password_hash=hash_password(password), full_name=full_name)
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise AppError("email_taken", "An account with this email already exists.", 409) from None
    refresh = issue_refresh_token(db, user.id, uuid.uuid4(), ip, user_agent)
    record_audit(db, actions.REGISTER, user.id, ip)
    db.commit()
    return user, create_access_token(user.id), refresh


def login_user(
    db: Session, email: str, password: str, ip: str | None, user_agent: str | None
) -> tuple[User, str, str]:
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        verify_password(_DUMMY_HASH, password)
        record_audit(db, actions.LOGIN_FAILED, None, ip, {"reason": "unknown_email"})  # never store the email
        db.commit()
        raise _invalid_credentials()

    now = _now()
    if user.locked_until is not None:
        if user.locked_until > now:
            record_audit(db, actions.LOGIN_FAILED, user.id, ip, {"reason": "locked"})
            db.commit()
            raise AppError(
                "account_locked",
                "Too many failed attempts. Try again later.",
                423,
                {"locked_until": user.locked_until.isoformat()},
            )
        user.locked_until = None
        user.failed_login_count = 0

    if not verify_password(user.password_hash, password):
        user.failed_login_count += 1
        if user.failed_login_count >= MAX_FAILED_LOGINS:
            user.locked_until = now + timedelta(minutes=LOCK_MINUTES)
        record_audit(db, actions.LOGIN_FAILED, user.id, ip, {"reason": "bad_password"})
        db.commit()
        raise _invalid_credentials()

    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = now
    refresh = issue_refresh_token(db, user.id, uuid.uuid4(), ip, user_agent)
    record_audit(db, actions.LOGIN, user.id, ip)
    db.commit()
    return user, create_access_token(user.id), refresh


def _revoke_family(db: Session, family_id: uuid.UUID) -> None:
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=_now())
    )


def _find_token(db: Session, raw: str | None) -> RefreshToken | None:
    if not raw:
        return None
    return db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw)))


def rotate_refresh(
    db: Session, raw: str | None, ip: str | None, user_agent: str | None
) -> tuple[User, str, str]:
    token = _find_token(db, raw)
    if token is None or token.expires_at <= _now():
        raise AppError("invalid_refresh", "Invalid or expired refresh token.", 401)
    if token.revoked_at is not None:
        _revoke_family(db, token.family_id)
        db.commit()
        raise AppError("refresh_reuse", "Refresh token reuse detected. Please sign in again.", 401)
    user = db.get(User, token.user_id)
    if user is None:
        raise AppError("invalid_refresh", "Invalid or expired refresh token.", 401)
    token.revoked_at = _now()
    new_raw = issue_refresh_token(db, user.id, token.family_id, ip, user_agent)
    db.commit()
    return user, create_access_token(user.id), new_raw


def logout(db: Session, raw: str | None, ip: str | None) -> None:
    token = _find_token(db, raw)
    if token is None:
        return
    if token.revoked_at is None:
        token.revoked_at = _now()
    record_audit(db, actions.LOGOUT, token.user_id, ip)
    db.commit()


def delete_account(db: Session, user: User, password: str, ip: str | None) -> None:
    if not verify_password(user.password_hash, password):
        record_audit(db, actions.LOGIN_FAILED, user.id, ip, {"reason": "delete_account"})
        db.commit()
        raise _invalid_credentials()
    record_audit(db, actions.DELETE_ACCOUNT, user.id, ip)
    db.delete(user)  # refresh tokens go via ON DELETE CASCADE; audit rows keep, user_id -> NULL
    db.commit()
