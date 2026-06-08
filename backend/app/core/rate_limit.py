"""Per-key in-memory token bucket rate limiter.

Each API key (identified by its stored hash) gets its own bucket with
capacity ``rate_limit_per_min`` and a refill rate of
``rate_limit_per_min / 60`` tokens per second.

Known limitation: state is per-process. Under N uvicorn workers the
effective limit is N x rate_limit_per_min, and buckets reset on process
restart. Use a Redis-backed limiter for multi-process deployments.
"""

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass


@dataclass
class _Bucket:
    tokens: float
    last_refill: float


class TokenBucketRateLimiter:
    """Thread-safe in-memory token bucket limiter keyed by string."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._buckets: dict[str, _Bucket] = {}
        self._lock = threading.Lock()

    def check(self, key: str, capacity: int) -> tuple[bool, float]:
        """Try to consume one token from `key`'s bucket.

        Returns ``(allowed, retry_after_seconds)``. ``retry_after_seconds``
        is 0.0 when allowed, otherwise the time until one token refills.
        """
        if capacity <= 0:
            return False, 60.0
        refill_rate = capacity / 60.0
        now = self._clock()
        with self._lock:
            bucket = self._buckets.get(key)
            if bucket is None:
                bucket = _Bucket(tokens=float(capacity), last_refill=now)
                self._buckets[key] = bucket
            else:
                elapsed = max(0.0, now - bucket.last_refill)
                bucket.tokens = min(
                    float(capacity), bucket.tokens + elapsed * refill_rate
                )
                bucket.last_refill = now
            if bucket.tokens >= 1.0:
                bucket.tokens -= 1.0
                return True, 0.0
            retry_after = (1.0 - bucket.tokens) / refill_rate
            return False, retry_after

    def reset(self) -> None:
        """Drop all bucket state (used by tests)."""
        with self._lock:
            self._buckets.clear()


# Process-wide limiter instance. Overridable in tests via
# `app.dependency_overrides[get_rate_limiter]`.
_rate_limiter = TokenBucketRateLimiter()


def get_rate_limiter() -> TokenBucketRateLimiter:
    """FastAPI dependency returning the process-wide rate limiter."""
    return _rate_limiter
