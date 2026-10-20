from fastapi import Depends, Header
from sqlalchemy.orm import Session

from app.auth.models import User
from app.auth.tokens import decode_access_token
from app.core.db import get_db
from app.core.errors import AppError


def get_current_user(
    db: Session = Depends(get_db), authorization: str | None = Header(default=None)
) -> User:
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise AppError("invalid_token", "Invalid or expired token.", 401)
    user = db.get(User, decode_access_token(token.strip()))
    if user is None:
        raise AppError("invalid_token", "Invalid or expired token.", 401)
    return user
