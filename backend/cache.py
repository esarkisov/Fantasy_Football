"""Thread-safe in-memory TTL cache for Sleeper API aggregated responses."""

# =============================================================================
# FILE OVERVIEW: backend/cache.py
# =============================================================================
# Simple thread-safe dictionary cache with per-entry expiration (default 5 min).
# Used by backend/app.py so repeat page loads serve instantly without hammering
# Sleeper's API rate limits. Cleared automatically on sync or ?refresh=1.
# =============================================================================

from threading import Lock
import time
from typing import Any


class TTLCache:
    """Bounded in-memory key-value cache with per-entry time-to-live."""

    def __init__(self, default_ttl: float = 300.0, max_entries: int = 512):
        self.default_ttl = default_ttl
        self.max_entries = max_entries
        self._lock = Lock()
        self._store: dict[str, tuple[float, Any]] = {}

    def get(self, key: str) -> Any | None:
        now = time.monotonic()
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return None
            expires_at, value = entry
            if now >= expires_at:
                self._store.pop(key, None)
                return None
            return value

    def set(self, key: str, value: Any, ttl: float | None = None) -> None:
        ttl_seconds = self.default_ttl if ttl is None else ttl
        if ttl_seconds <= 0:
            return
        expires_at = time.monotonic() + ttl_seconds
        with self._lock:
            if len(self._store) >= self.max_entries and key not in self._store:
                self._evict_oldest_locked()
            self._store[key] = (expires_at, value)

    def invalidate_prefix(self, prefix: str) -> None:
        with self._lock:
            keys = [k for k in self._store if prefix in k]
            for k in keys:
                self._store.pop(k, None)

    def clear(self) -> None:
        with self._lock:
            self._store.clear()

    def _evict_oldest_locked(self) -> None:
        now = time.monotonic()
        expired = [k for k, (exp, _) in self._store.items() if now >= exp]
        for k in expired:
            self._store.pop(k, None)
        if len(self._store) >= self.max_entries and self._store:
            oldest_key = min(self._store, key=lambda k: self._store[k][0])
            self._store.pop(oldest_key, None)
