import threading
import time
from collections import deque
from typing import Deque, Dict


class SlidingWindowRateLimiter:
    """Thread-safe per-key sliding-window rate limiter (e.g., 28 req/min for TMS API key)."""

    def __init__(self, max_requests: int = 28, window_seconds: float = 60.0):
        self.max_requests = max(1, max_requests)
        self.window_seconds = window_seconds
        self._lock = threading.Lock()
        self._events: Dict[str, Deque[float]] = {}

    def acquire(self, key: str, block: bool = True, max_wait: float = 15.0) -> float:
        """Reserve a slot for `key`. Returns seconds slept (0.0 if immediate)."""
        start = time.monotonic()
        total_slept = 0.0
        while True:
            with self._lock:
                now = time.monotonic()
                q = self._events.setdefault(key, deque())
                cutoff = now - self.window_seconds
                while q and q[0] <= cutoff:
                    q.popleft()
                if len(q) < self.max_requests:
                    q.append(now)
                    return total_slept
                wait_for = max(0.05, (q[0] + self.window_seconds) - now)
            if not block:
                raise RateLimitExceeded(wait_for)
            if (time.monotonic() - start) + wait_for > max_wait:
                raise RateLimitExceeded(wait_for)
            time.sleep(wait_for)
            total_slept += wait_for

    def remaining(self, key: str) -> int:
        with self._lock:
            now = time.monotonic()
            q = self._events.get(key)
            if not q:
                return self.max_requests
            cutoff = now - self.window_seconds
            while q and q[0] <= cutoff:
                q.popleft()
            return max(0, self.max_requests - len(q))


class RateLimitExceeded(Exception):
    def __init__(self, retry_after: float):
        self.retry_after = retry_after
        super().__init__(f"Rate limit exceeded; retry after {retry_after:.2f}s")
