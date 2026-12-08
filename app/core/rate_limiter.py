"""In-memory sliding-window rate limiter for authentication and sensitive endpoints."""

from collections import defaultdict, deque
from threading import Lock
import time
from typing import Deque, Dict, Tuple


class SlidingWindowRateLimiter:
    """Thread-safe sliding-window rate limiter keyed by client IP / action."""

    def __init__(self) -> None:
        self._events: Dict[str, Deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check_and_record(
        self, key: str, max_attempts: int, window_seconds: int
    ) -> Tuple[bool, int]:
        """Return (allowed, retry_after_seconds)."""
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            q = self._events[key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= max_attempts:
                retry_after = max(1, int(window_seconds - (now - q[0])))
                return False, retry_after
            q.append(now)
            return True, 0

    def reset(self, key: str) -> None:
        with self._lock:
            self._events.pop(key, None)

    def clear_all(self) -> None:
        with self._lock:
            self._events.clear()


rate_limiter = SlidingWindowRateLimiter()
