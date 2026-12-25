"""In-memory sliding-window rate limiter."""

import time
from collections import deque


class SlidingWindowRateLimiter:
    """Tracks per-user request timestamps inside a rolling time window."""

    def __init__(self, max_requests: int = 5, window_seconds: float = 10.0) -> None:
        if max_requests <= 0:
            raise ValueError("max_requests must be greater than 0")
        if window_seconds <= 0:
            raise ValueError("window_seconds must be greater than 0")
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._events: dict[str, deque[float]] = {}

    def check_and_record(self, user_id: str | int) -> tuple[bool, float]:
        """Return `(allowed, retry_after_seconds)` for `user_id`.

        Drops timestamps outside the active window; records the current timestamp
        only when the request is allowed.
        """
        key = str(user_id)
        now = time.monotonic()
        cutoff = now - self.window_seconds

        bucket = self._events.setdefault(key, deque())
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()

        if len(bucket) >= self.max_requests:
            retry_after = max(0.0, self.window_seconds - (now - bucket[0]))
            return False, retry_after

        bucket.append(now)
        return True, 0.0

    def reset(self, user_id: str | int | None = None) -> None:
        """Clear recorded timestamps for one user or all users."""
        if user_id is None:
            self._events.clear()
        else:
            self._events.pop(str(user_id), None)


chat_rate_limiter = SlidingWindowRateLimiter(max_requests=5, window_seconds=10.0)
