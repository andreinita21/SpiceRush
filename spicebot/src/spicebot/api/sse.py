"""Server-Sent Events: wire parser and a self-healing stream.

The stream is the bot's primary input. It can end for many reasons (30-minute lifetime, network
blips, a slow consumer, a second client using the same key) and missed events are never replayed,
so every (re)connection is announced to the consumer with a :class:`StreamSignal` and the consumer
must resynchronise from the snapshot the server sends first.

Server facts this code relies on (docs/API_ANALYSIS.md, section 4):
  * one stream per API key: a new connection silently closes the previous one;
  * opens are budgeted per team: 12 per minute, burst 12, one token back every 5 seconds;
  * a refused open is a 429, or an empty 500 carrying ``X-Limit-Budget`` when the client only
    accepts ``text/event-stream``;
  * a heartbeat arrives every 15 seconds, so silence means the connection is dead.
"""

from __future__ import annotations

import json
import logging
import random
from collections.abc import AsyncIterator
from dataclasses import dataclass
from enum import Enum
from typing import Any

import httpx

from spicebot.api import contract as c
from spicebot.api.errors import AuthError, Forbidden
from spicebot.config import Settings
from spicebot.logging_setup import event
from spicebot.util.ratelimit import AdaptiveTokenBucket
from spicebot.util.resilience import backoff_delay
from spicebot.util.timeutil import SYSTEM_CLOCK, Clock

log = logging.getLogger("spicebot.sse")

#: Label of the stream in errors and logs.
_ROUTE = "GET /stream"
#: The server keeps one stream per key; the second connection only lets a reconnect start before
#: the previous socket has finished closing.
_STREAM_CONNECTIONS = 2
#: Retry interval while the server cannot be reached at all (no TCP connection: nothing reached
#: it, so nothing counts against its open budget). Short, so that the stream is back within about
#: this long of the network: in game 13 our own budget and backoff added up to 15 s per try while
#: the auction went on (rounds of 10 s).
_UNREACHABLE_RETRY_S = 0.5


@dataclass(frozen=True, slots=True)
class StreamEvent:
    name: str
    data: Any
    recv_monotonic: float
    recv_wall_ms: float
    seq: int


class SignalKind(Enum):
    CONNECTED = "connected"  # a new connection is open; a fresh snapshot follows
    DISCONNECTED = "disconnected"  # the connection ended; events may be missed until CONNECTED


@dataclass(frozen=True, slots=True)
class StreamSignal:
    kind: SignalKind
    reason: str
    connection: int
    at_monotonic: float


class SseParser:
    """Incremental parser for the text/event-stream format (one line at a time, no newline)."""

    def __init__(self) -> None:
        self._event: str | None = None
        self._data: list[str] = []

    def feed(self, line: str) -> tuple[str, str] | None:
        """Return ``(event_name, data)`` when a blank line completes an event, else ``None``."""
        if line == "":
            if self._event is None and not self._data:
                return None
            name, data = self._event or "message", "\n".join(self._data)
            self._event, self._data = None, []
            return name, data
        if line.startswith(":"):
            return None  # comment / keep-alive
        field, sep, value = line.partition(":")
        if sep and value.startswith(" "):
            value = value[1:]
        if field == "event":
            self._event = value
        elif field == "data":
            self._data.append(value)
        # "id" and "retry" are not used by this server; unknown fields are ignored per the spec.
        return None


class EventStream:
    """Async iterator over server events that reconnects forever, within its own budget.

    Yields :class:`StreamEvent` and :class:`StreamSignal`. Raises :class:`AuthError` or
    :class:`Forbidden` when the server rejects the credentials: retrying would only burn the
    failed-authentication budget shared by everyone behind the same IP address.
    """

    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        clock: Clock = SYSTEM_CLOCK,
        rng: random.Random | None = None,
    ) -> None:
        if not settings.server.base_url or not settings.server.api_key:
            raise ValueError("EventStream needs server.base_url and server.api_key")
        self._s = settings.stream
        self._clock = clock
        self._rng = rng or random.Random()
        h = settings.http
        self._http = httpx.AsyncClient(
            base_url=settings.server.base_url,
            headers={
                c.HEADER_API_KEY: settings.server.api_key,
                "Accept": c.STREAM_ACCEPT,
                "Cache-Control": "no-cache",
            },
            # The read timeout doubles as the liveness check: heartbeats keep a healthy stream busy.
            timeout=httpx.Timeout(
                connect=h.connect_timeout_s,
                read=self._s.stale_after_s,
                write=h.write_timeout_s,
                pool=h.pool_timeout_s,
            ),
            limits=httpx.Limits(max_connections=_STREAM_CONNECTIONS, max_keepalive_connections=0),
            verify=settings.server.verify_tls,
            transport=transport,
            follow_redirects=False,
        )
        rl = settings.rate_limit
        self._opens = AdaptiveTokenBucket(
            self._s.opens_per_minute / 60.0,
            self._s.opens_burst,
            clock,
            decrease_factor=rl.decrease_factor,
            min_rate_fraction=rl.min_rate_fraction,
            recovery_s=self._s.recovery_s,
        )
        self._closed = False
        self._seq = 0
        self.connections = 0
        self.events_received = 0
        self.last_event_monotonic: float | None = None
        self.connected = False

    async def aclose(self) -> None:
        self._closed = True
        await self._http.aclose()

    def stats(self) -> dict[str, Any]:
        idle = (
            None
            if self.last_event_monotonic is None
            else round(self._clock.monotonic() - self.last_event_monotonic, 2)
        )
        return {
            "connected": self.connected,
            "connections": self.connections,
            "events": self.events_received,
            "idle_s": idle,
            "open_budget": self._opens.snapshot(),
        }

    async def __aiter__(self) -> AsyncIterator[StreamEvent | StreamSignal]:
        failures = 0
        unreachable = False  # the last attempt never reached the server
        while not self._closed:
            # An attempt after one that never reached the server takes no token of our open budget:
            # the server counted nothing, and the budget would only delay the return (by 10 s a try).
            wait = 0.0 if unreachable else self._opens.try_acquire()
            if wait > 0:
                event(log, logging.INFO, "stream_open_throttled", wait_s=round(wait, 2))
                await self._clock.sleep(wait)
                continue
            unreachable = False
            self.connections += 1
            conn = self.connections
            reason = "closed by server"
            got_events = False
            limited = False
            try:
                async with self._http.stream("GET", c.PATH_STREAM) as response:
                    status = response.status_code
                    if status == 401:
                        raise AuthError("stream rejected the API key", route=_ROUTE, status=status)
                    if status == 403:
                        raise Forbidden("stream forbidden for this key", route=_ROUTE, status=status)
                    if status != 200:
                        await response.aread()
                        budget = response.headers.get(c.HEADER_LIMIT_BUDGET)
                        limited = status == 429 or budget in (
                            c.BUDGET_STREAM_RECONNECTS,
                            c.BUDGET_STREAM_ADMISSION,
                        )
                        reason = f"open refused: HTTP {status}" + (f" ({budget})" if budget else "")
                    else:
                        self.connected = True
                        event(log, logging.INFO, "stream_connected", connection=conn)
                        yield StreamSignal(SignalKind.CONNECTED, "open", conn, self._clock.monotonic())
                        parser = SseParser()
                        async for line in response.aiter_lines():
                            parsed = parser.feed(line)
                            if parsed is None:
                                continue
                            name, raw = parsed
                            now = self._clock.monotonic()
                            self.last_event_monotonic = now
                            got_events = True
                            try:
                                data = json.loads(raw) if raw else None
                            except ValueError:
                                event(log, logging.WARNING, "stream_bad_json", name=name, size=len(raw))
                                continue
                            self._seq += 1
                            self.events_received += 1
                            yield StreamEvent(name, data, now, self._clock.wall_ms(), self._seq)
            except (AuthError, Forbidden):
                self.connected = False
                raise
            except httpx.ReadTimeout:
                reason = f"no data for {self._s.stale_after_s:g}s"
            except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
                reason = f"transport error: {type(exc).__name__}"
                unreachable = True
            except httpx.TransportError as exc:
                reason = f"transport error: {type(exc).__name__}"
            except GeneratorExit:
                self.connected = False
                raise
            was_connected, self.connected = self.connected, False
            if self._closed:
                break
            if was_connected:
                yield StreamSignal(SignalKind.DISCONNECTED, reason, conn, self._clock.monotonic())
            # A connection that delivered events was healthy: reconnect promptly. Otherwise back off.
            failures = 0 if got_events else failures + 1
            if limited:
                self._opens.penalize(self._s.limit_backoff_s)
                delay = self._s.limit_backoff_s
            elif unreachable:
                delay = _UNREACHABLE_RETRY_S
            elif failures == 0:
                delay = 0.0
            else:
                delay = backoff_delay(
                    failures - 1,
                    base_s=self._s.reconnect_base_s,
                    cap_s=self._s.reconnect_cap_s,
                    jitter=self._s.jitter,
                    rng=self._rng,
                )
            event(
                log,
                logging.WARNING,
                "stream_disconnected",
                connection=conn,
                reason=reason,
                retry_in_s=round(delay, 2),
            )
            if delay > 0:
                await self._clock.sleep(delay)
