from app.core.rate_limit import TokenBucketRateLimiter, get_rate_limiter


class FakeClock:
    """Deterministic clock for the limiter (no real time in tests)."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def test_allows_up_to_capacity_then_blocks() -> None:
    clock = FakeClock()
    limiter = TokenBucketRateLimiter(clock=clock)
    for _ in range(5):
        allowed, retry_after = limiter.check("k", 5)
        assert allowed
        assert retry_after == 0.0
    allowed, retry_after = limiter.check("k", 5)
    assert not allowed
    assert retry_after > 0


def test_retry_after_matches_refill_rate() -> None:
    clock = FakeClock()
    limiter = TokenBucketRateLimiter(clock=clock)
    for _ in range(60):
        limiter.check("k", 60)
    allowed, retry_after = limiter.check("k", 60)
    assert not allowed
    # 60/min -> 1 token per second; empty bucket needs ~1s for one token
    assert 0.9 <= retry_after <= 1.1


def test_bucket_refills_over_time() -> None:
    clock = FakeClock()
    limiter = TokenBucketRateLimiter(clock=clock)
    for _ in range(5):
        limiter.check("k", 5)
    assert limiter.check("k", 5)[0] is False
    # 5/min -> one token every 12 seconds
    clock.advance(12.0)
    allowed, _ = limiter.check("k", 5)
    assert allowed
    # And it was only one token
    assert limiter.check("k", 5)[0] is False


def test_refill_caps_at_capacity() -> None:
    clock = FakeClock()
    limiter = TokenBucketRateLimiter(clock=clock)
    limiter.check("k", 5)
    clock.advance(3600.0)
    # After a long idle period only `capacity` requests succeed
    results = [limiter.check("k", 5)[0] for _ in range(6)]
    assert results == [True, True, True, True, True, False]


def test_buckets_are_independent_per_key() -> None:
    clock = FakeClock()
    limiter = TokenBucketRateLimiter(clock=clock)
    for _ in range(5):
        assert limiter.check("a", 5)[0]
    assert limiter.check("a", 5)[0] is False
    # Key "b" is unaffected
    assert limiter.check("b", 5)[0] is True


def test_zero_capacity_always_blocks() -> None:
    limiter = TokenBucketRateLimiter(clock=lambda: 0.0)
    allowed, retry_after = limiter.check("k", 0)
    assert not allowed
    assert retry_after == 60.0


def test_reset_clears_state() -> None:
    clock = FakeClock()
    limiter = TokenBucketRateLimiter(clock=clock)
    for _ in range(5):
        limiter.check("k", 5)
    assert limiter.check("k", 5)[0] is False
    limiter.reset()
    assert limiter.check("k", 5)[0] is True


def test_get_rate_limiter_returns_singleton() -> None:
    assert get_rate_limiter() is get_rate_limiter()
