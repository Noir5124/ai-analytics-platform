from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.errors import AppError

_hasher = PasswordHasher()  # argon2id by default

MIN_LENGTH = 10
MIN_CLASSES = 2


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def validate_password_policy(password: str) -> None:
    classes = sum(
        [
            any(c.islower() for c in password),
            any(c.isupper() for c in password),
            any(c.isdigit() for c in password),
            any(not c.isalnum() for c in password),
        ]
    )
    if len(password) < MIN_LENGTH or classes < MIN_CLASSES:
        raise AppError(
            "weak_password",
            f"Password must be at least {MIN_LENGTH} characters and mix at least "
            f"{MIN_CLASSES} of: lowercase, uppercase, digits, symbols.",
            400,
        )
