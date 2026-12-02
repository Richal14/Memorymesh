"""A small rate limiter: at most N requests per minute from one visitor.

Online, anybody can reach the API. Without a limit, one script could flood
the free database or keep the server busy for everyone else. This keeps a
list of recent request times per visitor (their internet address) and says
"no" once there are too many in the last minute.

Kept in memory on purpose: it's simple, needs no extra service, and resets
when the server restarts, which is fine for a demo.
"""

import threading
import time
from collections import defaultdict, deque


class RateLimiter:
    """Allow at most `limit` requests per `window` seconds for each key."""

    def __init__(self, limit: int, window: float = 60.0):
        self.limit = limit
        self.window = window
        self._hits = defaultdict(deque)  # key -> times of its recent requests
        self._lock = threading.Lock()    # requests arrive on several threads

    def allow(self, key: str, now: float | None = None) -> bool:
        """Record one request for `key`. False means: too many, refuse it."""
        if self.limit <= 0:  # 0 = no limit
            return True
        now = time.monotonic() if now is None else now
        with self._lock:
            hits = self._hits[key]
            # Forget requests older than the window.
            while hits and hits[0] <= now - self.window:
                hits.popleft()
            if len(hits) >= self.limit:
                return False
            hits.append(now)
            # Don't let the table of visitors grow forever.
            if len(self._hits) > 10_000:
                self._forget_quiet_keys(now)
            return True

    def retry_after(self, key: str, now: float | None = None) -> int:
        """Seconds until `key` may send another request (at least 1)."""
        now = time.monotonic() if now is None else now
        with self._lock:
            hits = self._hits.get(key)
            if not hits:
                return 1
            return max(1, int(hits[0] + self.window - now) + 1)

    def _forget_quiet_keys(self, now: float) -> None:
        """Drop visitors with no request inside the window (lock already held)."""
        for key in [k for k, hits in self._hits.items() if not hits or hits[-1] <= now - self.window]:
            del self._hits[key]


def client_address(headers, fallback: str) -> str:
    """The visitor's internet address.

    Online, requests pass through the hosts' proxies, which put the original
    address first in the X-Forwarded-For header. Locally there is no proxy.
    """
    forwarded = headers.get("x-forwarded-for", "")
    first = forwarded.split(",")[0].strip()
    return first or fallback
