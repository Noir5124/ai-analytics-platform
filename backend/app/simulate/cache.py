"""Small thread-safe LRU for what-if state (decrypted pipelines, cleaned frames), keyed by (run id, kind).
Entries are only ever loaded after the caller has checked the run belongs to the requesting user."""
from collections import OrderedDict
from collections.abc import Callable
from threading import Lock
from typing import Any

MAX_ENTRIES = 8


class LruCache:
    def __init__(self, max_entries: int = MAX_ENTRIES):
        self._max = max_entries
        self._items: OrderedDict[tuple, Any] = OrderedDict()
        self._lock = Lock()

    def get_or_load(self, key: tuple, loader: Callable[[], Any]) -> Any:
        with self._lock:
            if key in self._items:
                self._items.move_to_end(key)
                return self._items[key]
        value = loader()  # outside the lock: decrypting and unpickling must not block other runs
        with self._lock:
            self._items[key] = value
            self._items.move_to_end(key)
            while len(self._items) > self._max:
                self._items.popitem(last=False)
        return value

    def clear(self) -> None:
        with self._lock:
            self._items.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._items)

    def __contains__(self, key: tuple) -> bool:
        with self._lock:
            return key in self._items


whatif_cache = LruCache()
