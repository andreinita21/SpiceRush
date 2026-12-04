from __future__ import annotations

import random

from hypothesis import given, settings
from hypothesis import strategies as st

from conftest import run
from spicebot.util.clocksync import ClockSync
from spicebot.util.ratelimit import AdaptiveTokenBucket, Cooldown
from spicebot.util.resilience import BreakerState, CircuitBreaker, LatencyStats, backoff_delay
from spicebot.util.timeutil import FakeClock


def bucket(clock: FakeClock, rate: float = 10.0, burst: float = 5.0) -> AdaptiveTokenBucket:
    return AdaptiveTokenBucket(
        rate, burst, clock, decrease_factor=0.5, min_rate_fraction=0.1, recovery_s=10.0
    )


# ---------------------------------------------------------------- token bucket


def test_bucket_allows_burst_then_reports_exact_wait() -> None:
    clock = FakeClock()
    b = bucket(clock)
    assert [b.try_acquire() for _ in range(5)] == [0.0] * 5
    wait = b.try_acquire()
    assert abs(wait - 0.1) < 1e-9  # one token at 10/s
    clock.advance(wait)
    assert b.try_acquire() == 0.0


def test_bucket_never_exceeds_burst_after_idle() -> None:
    clock = FakeClock()
    b = bucket(clock)
    clock.advance(1000)
    assert b.tokens == 5.0


def test_penalize_blocks_then_slows_then_recovers() -> None:
    clock = FakeClock()
    b = bucket(clock)
    b.penalize(2.0)
    assert abs(b.try_acquire() - 2.0) < 1e-9 and b.throttled_count == 1
    assert abs(b.rate - 5.0) < 1e-9  # halved
    for _ in range(10):
        b.penalize(0.0)
    assert abs(b.rate - 1.0) < 1e-9  # floor = 10% of nominal
    clock.advance(5.0)
    assert 5.9 < b.rate < 6.1  # linear recovery: +nominal * 5/10
    clock.advance(100.0)
    assert b.rate == 10.0


@given(
    st.lists(st.tuples(st.floats(0, 2), st.booleans()), max_size=200), st.floats(0.5, 50), st.floats(1, 20)
)
@settings(max_examples=150, deadline=None)
def test_bucket_never_grants_more_than_rate_allows(
    steps: list[tuple[float, bool]], rate: float, burst: float
) -> None:
    clock = FakeClock()
    b = AdaptiveTokenBucket(rate, burst, clock, decrease_factor=0.5, min_rate_fraction=0.1, recovery_s=30.0)
    start, granted = clock.monotonic(), 0
    for dt, penalize in steps:
        clock.advance(dt)
        if penalize:
            b.penalize(dt)
        if b.try_acquire() == 0.0:
            granted += 1
    assert granted <= burst + rate * (clock.monotonic() - start) + 1e-6


def test_cooldown() -> None:
    clock = FakeClock()
    cd = Cooldown(clock)
    assert cd.remaining() == 0.0
    cd.mark(0.5)
    clock.advance(0.2)
    assert abs(cd.remaining() - 0.3) < 1e-9
    cd.push(0.1)  # a shorter server hint never shortens what we already know
    assert abs(cd.remaining() - 0.3) < 1e-9
    clock.advance(1)
    assert cd.remaining() == 0.0


# ---------------------------------------------------------------- backoff, breaker, latency


@given(st.integers(0, 30), st.floats(0.01, 5), st.floats(0.01, 60), st.floats(0, 1), st.integers(0, 2**32))
def test_backoff_is_bounded(attempt: int, base: float, cap: float, jitter: float, seed: int) -> None:
    d = backoff_delay(attempt, base_s=base, cap_s=cap, jitter=jitter, rng=random.Random(seed))
    ceiling = min(cap, base * 2.0**attempt)
    assert ceiling * (1 - jitter) - 1e-9 <= d <= ceiling + 1e-9


def test_backoff_grows_without_jitter() -> None:
    rng = random.Random(1)
    delays = [backoff_delay(n, base_s=0.1, cap_s=2.0, jitter=0.0, rng=rng) for n in range(7)]
    assert delays == [0.1, 0.2, 0.4, 0.8, 1.6, 2.0, 2.0]


def test_breaker_opens_probes_and_closes() -> None:
    clock = FakeClock()
    br = CircuitBreaker(3, 2.0, clock)
    for _ in range(2):
        assert br.allow()
        br.record_failure()
    assert br.state is BreakerState.CLOSED
    br.record_failure()
    assert br.state is BreakerState.OPEN and not br.allow() and br.opened_count == 1
    assert abs(br.retry_in() - 2.0) < 1e-9
    clock.advance(2.0)
    assert br.allow() and br.state is BreakerState.HALF_OPEN
    assert not br.allow()  # only one probe at a time
    br.record_failure()  # failed probe re-opens immediately
    assert br.state is BreakerState.OPEN and br.opened_count == 2
    clock.advance(2.0)
    assert br.allow()
    br.record_success()
    assert br.state is BreakerState.CLOSED and br.allow()


def test_breaker_success_resets_failure_streak_and_neutral_frees_probe() -> None:
    clock = FakeClock()
    br = CircuitBreaker(2, 1.0, clock)
    br.record_failure()
    br.record_success()
    br.record_failure()
    assert br.state is BreakerState.CLOSED
    br.record_failure()
    clock.advance(1.0)
    assert br.allow()
    br.record_neutral()  # e.g. the probe was cancelled
    assert br.allow()


def test_latency_percentiles() -> None:
    s = LatencyStats(maxlen=100)
    assert s.percentile(50) is None and s.summary()["p95_ms"] is None
    for v in range(1, 101):
        s.add(float(v))
    assert (s.percentile(50), s.percentile(95), s.percentile(99), s.percentile(100)) == (
        50.0,
        95.0,
        99.0,
        100.0,
    )
    s.add(1000.0)  # window slides: the oldest sample (1.0) is dropped
    assert s.min() == 2.0 and s.max() == 1000.0 and s.count == 101


# ---------------------------------------------------------------- clock sync


def test_clock_sync_needs_an_upper_bound_first() -> None:
    assert ClockSync().estimate() is None and ClockSync().to_local_ms(0) is None


@given(
    st.floats(-5000, 5000),
    st.lists(st.tuples(st.floats(0, 5000), st.floats(0.5, 80), st.floats(0.5, 80)), min_size=1, max_size=60),
)
@settings(max_examples=200, deadline=None)
def test_date_header_bounds_always_contain_the_true_offset(
    offset: float, samples: list[tuple[float, float, float]]
) -> None:
    """Simulate requests at arbitrary times with arbitrary up/down delays; offset = local - server."""
    cs = ClockSync()
    base_server = 1_800_000_000_000.0
    for at, up, down in samples:
        stamp_server = base_server + at + up  # server stamps the response on arrival of the request
        t_send = base_server + at + offset
        t_recv = stamp_server + down + offset
        cs.observe_date_header(t_send, t_recv, int(stamp_server // 1000))
    est = cs.estimate()
    assert est is not None
    assert est.low_ms - 1e-6 <= offset <= est.high_ms + 1e-6
    assert est.high_ms - est.low_ms <= 1000.0 + 160.0 + 1e-6  # one second of header resolution + delays


def test_event_stamps_tighten_the_upper_bound_and_safe_deadline_is_early() -> None:
    cs = ClockSync()
    true_offset = 250.0
    cs.observe_date_header(1_000_000 + true_offset, 1_000_040 + true_offset, 1_000)  # server time 1_000_020
    wide = cs.estimate()
    assert wide is not None and wide.high_ms - wide.low_ms > 900
    cs.observe_server_stamp(server_ms=2_000_000, local_recv_ms=2_000_000 + true_offset + 7)  # 7 ms delivery
    tight = cs.estimate()
    assert tight is not None and tight.high_ms == true_offset + 7 and tight.low_ms <= true_offset
    deadline_server = 3_000_000.0
    assert cs.latest_safe_local_ms(deadline_server) <= deadline_server + true_offset


def test_clock_sync_recovers_when_bounds_cross() -> None:
    cs = ClockSync()
    cs.observe_date_header(5_000.0, 5_010.0, 3)  # low = 1000
    cs.observe_server_stamp(10_000.0, 10_500.0)  # high = 500 < low: clocks moved
    est = cs.estimate()
    assert est is not None and est.low_ms <= est.high_ms == 500.0


def test_fake_clock_sleep_advances_time() -> None:
    clock = FakeClock()
    t0 = clock.monotonic()
    run(clock.sleep(1.5))
    assert clock.monotonic() - t0 == 1.5 and clock.slept == [1.5]
