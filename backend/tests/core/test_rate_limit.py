from app.core.rate_limit import TokenBucketRateLimiter


class FakeClock:
    """Manually-advanced monotonic clock for deterministic rate-limit tests."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def test_allows_up_to_capacity_then_blocks() -> None:
    clock = FakeClock()
    limiter = TokenBucketRateLimiter(clock=clock)
    # capacity 5 => 5 requests allowed immediately, 6th blocked.
    for _ in range(5):
        allowed, retry = limiter.allow("k", 5)
        assert allowed is True
        assert retry == 0
    allowed, retry = limiter.allow("k", 5)
    assert allowed is False
    assert retry >= 1


def test_refill_restores_tokens() -> None:
    clock = FakeClock()
    limiter = TokenBucketRateLimiter(clock=clock)
    # 60/min => 1 token/sec. Drain the bucket.
    for _ in range(60):
        assert limiter.allow("k", 60)[0] is True
    assert limiter.allow("k", 60)[0] is False
    # After 1 second exactly one token refills.
    clock.advance(1.0)
    assert limiter.allow("k", 60)[0] is True
    assert limiter.allow("k", 60)[0] is False


def test_buckets_are_independent_per_key() -> None:
    clock = FakeClock()
    limiter = TokenBucketRateLimiter(clock=clock)
    assert limiter.allow("a", 1)[0] is True
    assert limiter.allow("a", 1)[0] is False
    # Different key has its own full bucket.
    assert limiter.allow("b", 1)[0] is True


def test_retry_after_is_seconds_until_token() -> None:
    clock = FakeClock()
    limiter = TokenBucketRateLimiter(clock=clock)
    # 60/min => 1 token/sec. Use the only-allowed first token.
    assert limiter.allow("k", 60)[0] is True
    # Drain remaining 59.
    for _ in range(59):
        limiter.allow("k", 60)
    allowed, retry = limiter.allow("k", 60)
    assert allowed is False
    # Need ~1 second for the next token.
    assert retry == 1


def test_does_not_exceed_capacity_on_long_idle() -> None:
    clock = FakeClock()
    limiter = TokenBucketRateLimiter(clock=clock)
    limiter.allow("k", 5)  # spend one
    clock.advance(10_000)  # idle a long time
    # Bucket caps at capacity (5), so only 5 allowed even after huge idle.
    allowed_count = sum(1 for _ in range(10) if limiter.allow("k", 5)[0])
    assert allowed_count == 5


def test_reset_clears_buckets() -> None:
    clock = FakeClock()
    limiter = TokenBucketRateLimiter(clock=clock)
    assert limiter.allow("k", 1)[0] is True
    assert limiter.allow("k", 1)[0] is False
    limiter.reset()
    assert limiter.allow("k", 1)[0] is True
