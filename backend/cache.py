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
    """Bounded in-memory key-value cache with per-entry TTL and optional byte cap."""

    def __init__(
        self,
        default_ttl: float = 300.0,
        max_entries: int = 512,
        max_bytes: int | None = None,
    ):
        self.default_ttl = default_ttl
        self.max_entries = max_entries
        self.max_bytes = max_bytes
        self._lock = Lock()
        self._store: dict[str, tuple[float, Any, int]] = {}
        self._total_bytes = 0

    @staticmethod
    def _estimate_size(value: Any) -> int:
        if isinstance(value, (bytes, bytearray)):
            return len(value)
        if isinstance(value, str):
            return len(value.encode("utf-8", errors="ignore"))
        return 0

    def get(self, key: str) -> Any | None:
        now = time.monotonic()
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return None
            expires_at, value, size = entry
            if now >= expires_at:
                self._store.pop(key, None)
                self._total_bytes = max(0, self._total_bytes - size)
                return None
            return value

    def set(self, key: str, value: Any, ttl: float | None = None) -> None:
        ttl_seconds = self.default_ttl if ttl is None else ttl
        if ttl_seconds <= 0:
            return
        size = self._estimate_size(value) if self.max_bytes is not None else 0
        if self.max_bytes is not None and size > self.max_bytes:
            return
        expires_at = time.monotonic() + ttl_seconds
        with self._lock:
            existing = self._store.pop(key, None)
            if existing is not None:
                self._total_bytes = max(0, self._total_bytes - existing[2])
            self._evict_if_needed_locked(incoming_bytes=size)
            self._store[key] = (expires_at, value, size)
            self._total_bytes += size

    def invalidate_prefix(self, prefix: str) -> None:
        with self._lock:
            keys = [k for k in self._store if prefix in k]
            for k in keys:
                removed = self._store.pop(k, None)
                if removed is not None:
                    self._total_bytes = max(0, self._total_bytes - removed[2])

    def clear(self) -> None:
        with self._lock:
            self._store.clear()
            self._total_bytes = 0

    def _evict_if_needed_locked(self, incoming_bytes: int = 0) -> None:
        now = time.monotonic()
        needs_evict = len(self._store) >= self.max_entries or (
            self.max_bytes is not None and (self._total_bytes + incoming_bytes) > self.max_bytes
        )
        if not needs_evict:
            return
        expired = [k for k, (exp, _, _) in self._store.items() if now >= exp]
        for k in expired:
            removed = self._store.pop(k, None)
            if removed is not None:
                self._total_bytes = max(0, self._total_bytes - removed[2])
        while self._store and (
            len(self._store) >= self.max_entries
            or (self.max_bytes is not None and (self._total_bytes + incoming_bytes) > self.max_bytes)
        ):
            oldest_key = min(self._store, key=lambda k: self._store[k][0])
            removed = self._store.pop(oldest_key, None)
            if removed is not None:
                self._total_bytes = max(0, self._total_bytes - removed[2])
