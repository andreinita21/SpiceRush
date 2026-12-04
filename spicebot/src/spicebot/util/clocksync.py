"""Estimating the offset between the local clock and the server clock.

Auction deadlines arrive as absolute server times (``endsAtEpochMs``). To act shortly before a
deadline we need ``offset = local_clock - server_clock``. Two independent sources bound it:

1. **HTTP ``Date`` headers** (whole seconds). If a request left at local time ``t_send`` and its
   response arrived at ``t_recv`` with ``Date = d`` then, at the instant the server stamped it,
   the server clock was in ``[d, d + 1 s)`` and the local clock in ``[t_send, t_recv]``. Hence
   ``t_send - d - 1000 < offset <= t_recv - d``. Intersecting many samples narrows the interval
   to roughly one round trip.

2. **Server-stamped events**. An event created at server time ``s`` and received at local time
   ``r`` gives ``r - s = offset + delivery_delay`` with a non-negative delay, i.e. an upper
   bound ``offset <= r - s``.

The estimator keeps the tightest bounds seen within a sliding window, so slow drift is tracked.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class OffsetEstimate:
    offset_ms: float  # best guess for local_clock - server_clock
    low_ms: float
    high_ms: float
    samples: int

    @property
    def uncertainty_ms(self) -> float:
        return (self.high_ms - self.low_ms) / 2.0


#: The HTTP ``Date`` header carries whole seconds: the server's clock was anywhere within the
#: second that follows the value it sent.
_DATE_RESOLUTION_MS = 1000.0


class ClockSync:
    def __init__(self, window: int = 256) -> None:
        self._lows: deque[float] = deque(maxlen=window)
        self._highs: deque[float] = deque(maxlen=window)

    def observe_date_header(self, t_send_ms: float, t_recv_ms: float, server_date_s: int) -> None:
        d = server_date_s * 1000.0
        self._lows.append(t_send_ms - d - _DATE_RESOLUTION_MS)
        self._highs.append(t_recv_ms - d)

    def observe_server_stamp(self, server_ms: float, local_recv_ms: float) -> None:
        self._highs.append(local_recv_ms - server_ms)

    @property
    def samples(self) -> int:
        return len(self._lows) + len(self._highs)

    def estimate(self) -> OffsetEstimate | None:
        """Return the current estimate, or ``None`` until there is at least an upper bound.

        If clock drift or an inconsistent sample makes the bounds cross, the most recent samples
        win: the interval is rebuilt around the newest upper bound.
        """
        if not self._highs:
            return None
        high = min(self._highs)
        low = max(self._lows) if self._lows else high - _DATE_RESOLUTION_MS
        if low > high:
            high = self._highs[-1]
            low = min(low, high)
        return OffsetEstimate(offset_ms=(low + high) / 2.0, low_ms=low, high_ms=high, samples=self.samples)

    def to_local_ms(self, server_ms: float) -> float | None:
        """Convert a server timestamp to local wall-clock milliseconds (best estimate)."""
        est = self.estimate()
        return None if est is None else server_ms + est.offset_ms

    def latest_safe_local_ms(self, server_deadline_ms: float) -> float | None:
        """Earliest plausible local time of a server deadline (assumes the smallest offset).

        Use this, minus network and processing margins, when an action must land *before* the
        deadline: it errs on the side of acting too early rather than too late.
        """
        est = self.estimate()
        return None if est is None else server_deadline_ms + est.low_ms
