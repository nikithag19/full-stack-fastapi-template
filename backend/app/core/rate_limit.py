"""Per-key in-memory token bucket rate limiter.

KNOWN LIMITATION: state lives in process memory. Under multiple uvicorn
workers each worker keeps its own buckets, so the effective limit is
``N_workers * rate_limit_per_min``. For a true global limit use a shared store
(Redis). This is documented in MODELB_ANALYSIS.md and is acceptable for the
scope of this task.

The clock is injectable so tests can advance time deterministically rather than
sleeping. Production uses ``time.monotonic``.
"""

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field


@dataclass
class _Bucket:
    capacity: float
    tokens: float
    refill_per_sec: float
    updated_at: float


@dataclass
class TokenBucketRateLimiter:
    """Token bucket keyed by an arbitrary string (we key by ``key_hash``).

    capacity == ``rate_limit_per_min``; refill == ``rate_limit_per_min / 60``
    tokens per second. ``allow`` returns ``(ok, retry_after_seconds)``.
    """

    clock: Callable[[], float] = time.monotonic
    _buckets: dict[str, _Bucket] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def _refill(self, bucket: _Bucket, now: float) -> None:
        elapsed = now - bucket.updated_at
        if elapsed > 0:
            bucket.tokens = min(
                bucket.capacity, bucket.tokens + elapsed * bucket.refill_per_sec
            )
            bucket.updated_at = now

    def allow(self, key: str, rate_limit_per_min: int) -> tuple[bool, int]:
        """Try to consume one token for ``key``.

        Returns ``(True, 0)`` when allowed, or ``(False, retry_after)`` where
        ``retry_after`` is the integer seconds until at least one token is
        available (always >= 1 so clients back off).
        """
        capacity = float(rate_limit_per_min)
        refill_per_sec = rate_limit_per_min / 60.0
        now = self.clock()

        with self._lock:
            bucket = self._buckets.get(key)
            if bucket is None:
                # New bucket starts full, then immediately spends one token.
                bucket = _Bucket(
                    capacity=capacity,
                    tokens=capacity,
                    refill_per_sec=refill_per_sec,
                    updated_at=now,
                )
                self._buckets[key] = bucket
            else:
                # Capacity/refill can change if the key's limit was edited; keep
                # the live bucket in sync with the key's current configuration.
                bucket.capacity = capacity
                bucket.refill_per_sec = refill_per_sec
                self._refill(bucket, now)

            if bucket.tokens >= 1.0:
                bucket.tokens -= 1.0
                return True, 0

            # Not enough tokens: compute seconds until one is available.
            needed = 1.0 - bucket.tokens
            retry_after = (
                needed / refill_per_sec if refill_per_sec > 0 else float("inf")
            )
            # Round up to a whole second, minimum 1, so clients always wait.
            return False, max(1, int(retry_after) + (retry_after % 1 > 0))

    def reset(self) -> None:
        """Drop all buckets. Used between tests."""
        with self._lock:
            self._buckets.clear()


# Process-wide singleton used by the auth dependency. Tests override the
# dependency that returns this with one backed by an injected clock.
rate_limiter = TokenBucketRateLimiter()


def get_rate_limiter() -> TokenBucketRateLimiter:
    """FastAPI dependency returning the shared limiter (overridable in tests)."""
    return rate_limiter
