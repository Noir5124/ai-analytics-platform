import uuid

import pytest

from app.chat import ratelimit
from app.core.errors import AppError


@pytest.fixture(autouse=True)
def _clean():
    ratelimit.reset()
    yield
    ratelimit.reset()


def test_twenty_first_request_in_window_is_429():
    user = uuid.uuid4()
    for _ in range(20):
        ratelimit.check_rate(user)
    with pytest.raises(AppError) as exc:
        ratelimit.check_rate(user)
    assert exc.value.status_code == 429 and exc.value.code == "rate_limited"


def test_limit_is_per_user():
    a, b = uuid.uuid4(), uuid.uuid4()
    for _ in range(20):
        ratelimit.check_rate(a)
    ratelimit.check_rate(b)


def test_window_expires(monkeypatch):
    user, now = uuid.uuid4(), [1000.0]
    monkeypatch.setattr(ratelimit.time, "monotonic", lambda: now[0])
    for _ in range(20):
        ratelimit.check_rate(user)
    now[0] += 60.0
    ratelimit.check_rate(user)
