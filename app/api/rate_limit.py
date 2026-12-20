"""Lightweight thread-safe sliding-window rate limiter for task execution endpoints."""

from __future__ import annotations

import os
import threading
import time
from collections import defaultdict, deque


class SlidingWindowRateLimiter:
    """Tracks per-key request timestamps inside a rolling window (seconds)."""

    def __init__(self, max_requests: int = 60, window_sec: float = 60.0) -> None:
        self.max_requests = max_requests
        self.window_sec = window_sec
        self._lock = threading.Lock()
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str) -> tuple[bool, int]:
        """Return (allowed, retry_after_sec)."""
        if self.max_requests <= 0:
            return True, 0
        now = time.monotonic()
        cutoff = now - self.window_sec
        with self._lock:
            dq = self._hits[key]
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if len(dq) >= self.max_requests:
                retry_after = max(1, int(self.window_sec - (now - dq[0])) + 1)
                return False, retry_after
            dq.append(now)
            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


def _configured_limit() -> int:
    try:
        return int(os.environ.get("AGENTFLEET_RATE_LIMIT_PER_MIN", "60"))
    except ValueError:
        return 60


task_rate_limiter = SlidingWindowRateLimiter(
    max_requests=_configured_limit(),
    window_sec=60.0,
)
