import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from uuid import UUID

import jwt

from app.core.config import get_settings
from app.core.errors import AppError

_ALGORITHM = "HS256"


def create_access_token(user_id: UUID) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    claims = {
        "sub": str(user_id),
        "iat": now,
        "exp": now + timedelta(minutes=settings.ACCESS_TOKEN_MINUTES),
        "type": "access",
    }
    return jwt.encode(claims, settings.JWT_SECRET, algorithm=_ALGORITHM)


def decode_access_token(token: str) -> UUID:
    try:
        claims = jwt.decode(
            token,
            get_settings().JWT_SECRET,
            algorithms=[_ALGORITHM],
            options={"require": ["sub", "exp", "iat"]},
        )
        if claims.get("type") != "access":
            raise ValueError("wrong token type")
        return UUID(claims["sub"])
    except (jwt.PyJWTError, ValueError, KeyError):
        raise AppError("invalid_token", "Invalid or expired token.", 401) from None


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def new_refresh_token() -> tuple[str, str]:
    raw = secrets.token_urlsafe(48)
    return raw, hash_token(raw)
