from datetime import timedelta
from uuid import uuid4

import pytest

from app.auth.tokens import create_access_token, decode_access_token, hash_token, new_refresh_token
from app.core.errors import AppError


def test_access_token_roundtrip_and_expiry(freezer):
    uid = uuid4()
    t = create_access_token(uid)
    assert decode_access_token(t) == uid
    freezer.tick(timedelta(minutes=16))
    with pytest.raises(AppError):
        decode_access_token(t)


def test_garbage_token_rejected():
    with pytest.raises(AppError) as e:
        decode_access_token("garbage")
    assert e.value.code == "invalid_token" and e.value.status_code == 401


def test_wrong_type_rejected():
    from datetime import datetime, timezone

    import jwt

    from app.core.config import get_settings

    now = datetime.now(timezone.utc)
    claims = {"sub": str(uuid4()), "iat": now, "exp": now + timedelta(minutes=5), "type": "refresh"}
    t = jwt.encode(claims, get_settings().JWT_SECRET, algorithm="HS256")
    with pytest.raises(AppError) as e:
        decode_access_token(t)
    assert e.value.code == "invalid_token"


def test_refresh_token_hash_matches():
    raw, h = new_refresh_token()
    assert hash_token(raw) == h and raw != h
