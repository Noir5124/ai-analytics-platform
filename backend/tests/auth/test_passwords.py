import pytest

from app.auth.passwords import hash_password, validate_password_policy, verify_password
from app.core.errors import AppError


def test_hash_is_argon2id_and_verifies():
    h = hash_password("CorrectHorse9!")
    assert h.startswith("$argon2id$") and verify_password(h, "CorrectHorse9!")
    assert verify_password(h, "wrong") is False


def test_verify_never_raises_on_garbage_hash():
    assert verify_password("not-a-hash", "x") is False


@pytest.mark.parametrize("pw", ["short1A!", "aaaaaaaaaaaa", "1234567890"])
def test_weak_passwords_rejected(pw):
    with pytest.raises(AppError) as e:
        validate_password_policy(pw)
    assert e.value.code == "weak_password"


def test_policy_accepts_mixed():
    validate_password_policy("longpassword1")  # 13 chars, two classes


def test_policy_accepts_exactly_ten_chars_mixed():
    validate_password_policy("Abcdefg123")


def test_policy_rejects_nine_chars_mixed():
    with pytest.raises(AppError) as e:
        validate_password_policy("Abcdef123")
    assert e.value.code == "weak_password"
