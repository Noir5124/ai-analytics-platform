"""Per-user sliding-window limit shared by chat messages and AI role suggestions (spec §5: 20/min/user)."""
import threading
import time
import uuid
from collections import defaultdict, deque

from app.core.errors import AppError

_lock = threading.Lock()
_hits: dict[uuid.UUID, deque[float]] = defaultdict(deque)


def check_rate(user_id: uuid.UUID, limit: int = 20, window_s: float = 60.0) -> None:
    now = time.monotonic()
    with _lock:
        hits = _hits[user_id]
        while hits and now - hits[0] >= window_s:
            hits.popleft()
        if len(hits) >= limit:
            raise AppError("rate_limited", "Too many requests. Please try again later.", 429)
        hits.append(now)


def reset() -> None:
    """Tests only: forget every recorded request."""
    with _lock:
        _hits.clear()
