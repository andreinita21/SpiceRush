"""Backoff, circuit breaker and latency statistics."""

from __future__ import annotations

import random
from collections import deque
from enum import Enum

from spicebot.util.timeutil import Clock


def backoff_delay(attempt: int, *, base_s: float, cap_s: float, jitter: float, rng: random.Random) -> float:
    """Exponential backoff with jitter.

    ``attempt`` is 0 for the first retry. The un-jittered delay is ``min(cap, base * 2**attempt)``;
    ``jitter`` (0..1) is the fraction of that delay that is randomised downwards.
    """
    delay = min(cap_s, base_s * (2.0 ** max(0, attempt)))
    return delay * (1.0 - jitter * rng.random())


class BreakerState(Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitBreaker:
    """Fail fast after repeated infrastructure failures, then probe with a single request.

    Only transport errors and 5xx responses count as failures; game-rule rejections do not.
    """

    def __init__(self, failure_threshold: int, open_s: float, clock: Clock) -> None:
        self._threshold = failure_threshold
        self._open_s = open_s
        self._clock = clock
        self._failures = 0
        self._opened_at = 0.0
        self._probe_in_flight = False
        self.state = BreakerState.CLOSED
        self.opened_count = 0

    def allow(self) -> bool:
        if self.state is BreakerState.CLOSED:
            return True
        if self.state is BreakerState.OPEN:
            if self._clock.monotonic() - self._opened_at >= self._open_s:
                self.state = BreakerState.HALF_OPEN
                self._probe_in_flight = True
                return True
            return False
        # HALF_OPEN: exactly one probe at a time.
        if not self._probe_in_flight:
            self._probe_in_flight = True
            return True
        return False

    def retry_in(self) -> float:
        if self.state is BreakerState.OPEN:
            return max(0.0, self._open_s - (self._clock.monotonic() - self._opened_at))
        return 0.0

    def record_success(self) -> None:
        self._failures = 0
        self._probe_in_flight = False
        self.state = BreakerState.CLOSED

    def record_failure(self) -> None:
        self._probe_in_flight = False
        self._failures += 1
        if self.state is BreakerState.HALF_OPEN or self._failures >= self._threshold:
            if self.state is not BreakerState.OPEN:
                self.opened_count += 1
            self.state = BreakerState.OPEN
            self._opened_at = self._clock.monotonic()

    def record_neutral(self) -> None:
        """A request finished without telling us anything about server health (e.g. cancelled)."""
        self._probe_in_flight = False


class LatencyStats:
    """Sliding window of durations with percentile queries."""

    def __init__(self, maxlen: int = 512) -> None:
        self._values: deque[float] = deque(maxlen=maxlen)
        self.count = 0

    def add(self, value_ms: float) -> None:
        self._values.append(value_ms)
        self.count += 1

    def percentile(self, q: float) -> float | None:
        """Nearest-rank percentile, ``q`` in [0, 100]. ``None`` when there are no samples."""
        if not self._values:
            return None
        ordered = sorted(self._values)
        rank = max(1, min(len(ordered), int(-(-q * len(ordered) // 100))))
        return ordered[rank - 1]

    def min(self) -> float | None:
        return min(self._values) if self._values else None

    def max(self) -> float | None:
        return max(self._values) if self._values else None

    def summary(self) -> dict[str, float | int | None]:
        def r(v: float | None) -> float | None:
            return None if v is None else round(v, 1)

        return {
            "count": self.count,
            "p50_ms": r(self.percentile(50)),
            "p95_ms": r(self.percentile(95)),
            "p99_ms": r(self.percentile(99)),
            "max_ms": r(self.max()),
        }
