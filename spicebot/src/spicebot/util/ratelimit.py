"""Client-side rate limiting: token buckets that adapt when the server pushes back."""

from __future__ import annotations

from spicebot.util.timeutil import Clock

_EPSILON = 1e-9  # tokens
_MIN_WAIT_S = 1e-4  # shortest wait ever reported, so callers always make progress


class AdaptiveTokenBucket:
    """Token bucket with multiplicative decrease on server throttling and gradual recovery.

    * ``try_acquire`` never blocks: it returns ``0.0`` when a token was taken, otherwise the
      number of seconds until one will be available.
    * ``penalize`` is called when the server answers 429 for this budget: nothing is sent until
      ``retry_after`` has passed and the refill rate is cut by ``decrease_factor``.
    * The rate climbs back linearly to its nominal value over ``recovery_s``.
    """

    def __init__(
        self,
        rate_per_s: float,
        burst: float,
        clock: Clock,
        *,
        decrease_factor: float,
        min_rate_fraction: float,
        recovery_s: float,
    ) -> None:
        if rate_per_s <= 0 or burst < 1:
            raise ValueError("rate_per_s must be > 0 and burst >= 1")
        self.nominal_rate = rate_per_s
        self.burst = burst
        self._clock = clock
        self._decrease = decrease_factor
        self._min_rate = rate_per_s * min_rate_fraction
        self._recovery_s = recovery_s
        self._rate = rate_per_s
        self._tokens = burst
        self._updated = clock.monotonic()
        self._blocked_until = 0.0
        self.throttled_count = 0

    @property
    def rate(self) -> float:
        self._refill()
        return self._rate

    @property
    def tokens(self) -> float:
        self._refill()
        return self._tokens

    def _refill(self) -> None:
        now = self._clock.monotonic()
        elapsed = max(0.0, now - self._updated)
        self._updated = now
        self._tokens = min(self.burst, self._tokens + elapsed * self._rate)
        if self._rate < self.nominal_rate:
            self._rate = min(self.nominal_rate, self._rate + self.nominal_rate * elapsed / self._recovery_s)

    def try_acquire(self, n: float = 1.0) -> float:
        self._refill()
        now = self._clock.monotonic()
        wait = max(0.0, self._blocked_until - now)
        # Tolerate rounding: a deficit this small must not turn into a wait too short to ever elapse.
        if self._tokens + _EPSILON < n:
            wait = max(wait, (n - self._tokens) / self._rate)
        if wait > 0:
            return max(wait, _MIN_WAIT_S)
        self._tokens = max(0.0, self._tokens - n)
        return 0.0

    def penalize(self, retry_after_s: float) -> None:
        self._refill()
        self.throttled_count += 1
        self._blocked_until = max(self._blocked_until, self._clock.monotonic() + max(0.0, retry_after_s))
        self._rate = max(self._min_rate, self._rate * self._decrease)
        self._tokens = min(self._tokens, 1.0)

    def snapshot(self) -> dict[str, float]:
        self._refill()
        return {
            "rate": round(self._rate, 3),
            "nominal_rate": self.nominal_rate,
            "tokens": round(self._tokens, 2),
            "blocked_for_s": round(max(0.0, self._blocked_until - self._clock.monotonic()), 3),
            "throttled_count": self.throttled_count,
        }


class Cooldown:
    """Minimum spacing between attempts (the auction bid cooldown is enforced per team by the server)."""

    def __init__(self, clock: Clock) -> None:
        self._clock = clock
        self._next_allowed = 0.0

    def remaining(self) -> float:
        return max(0.0, self._next_allowed - self._clock.monotonic())

    def mark(self, cooldown_s: float) -> None:
        """Record that an attempt was just admitted by the server."""
        self._next_allowed = max(self._next_allowed, self._clock.monotonic() + max(0.0, cooldown_s))

    def push(self, wait_s: float) -> None:
        """Record a wait the server told us about (``retryAfterMs``)."""
        self.mark(wait_s)
