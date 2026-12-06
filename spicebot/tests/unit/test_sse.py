from __future__ import annotations

import json
import random
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest

from conftest import TEST_KEY, make_settings, run
from spicebot.api.errors import AuthError
from spicebot.api.sse import EventStream, SignalKind, SseParser, StreamEvent, StreamSignal
from spicebot.util.timeutil import FakeClock


def feed_all(lines: list[str]) -> list[tuple[str, str]]:
    p = SseParser()
    return [r for r in (p.feed(line) for line in lines) if r is not None]


def test_parser_basic_event() -> None:
    assert feed_all(["event:tick", 'data:{"tick":1}', ""]) == [("tick", '{"tick":1}')]


def test_parser_details() -> None:
    assert feed_all(
        [": keep-alive", "", "event: a", "data: x", "data: y", "", "data:only", "", "id: 7", "retry: 100", ""]
    ) == [
        ("a", "x\ny"),  # multi-line data joined by newlines, one leading space stripped
        ("message", "only"),  # default event name
    ]
    assert feed_all(["event:pending", "data:1"]) == []  # nothing dispatched without the blank line


def sse(name: str, data: Any) -> bytes:
    return f"event:{name}\ndata:{json.dumps(data)}\n\n".encode()


class Script:
    """Serves a scripted sequence of responses, one per stream open."""

    def __init__(self, *responses: Any) -> None:
        self.responses = list(responses)
        self.requests: list[httpx.Request] = []

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        item = self.responses.pop(0) if self.responses else httpx.Response(503)
        if isinstance(item, Exception):
            raise item
        if isinstance(item, httpx.Response):
            return item

        async def body() -> AsyncIterator[bytes]:
            for chunk in item:
                if isinstance(chunk, Exception):
                    raise chunk
                yield chunk

        return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=body())


async def collect(stream: EventStream, n: int) -> list[StreamEvent | StreamSignal]:
    out: list[StreamEvent | StreamSignal] = []
    async for item in stream:
        out.append(item)
        if len(out) >= n:
            break
    await stream.aclose()
    return out


def make_stream(script: Script, clock: FakeClock) -> EventStream:
    return EventStream(
        make_settings(), transport=httpx.MockTransport(script), clock=clock, rng=random.Random(0)
    )


def test_stream_yields_snapshot_then_reconnects_after_clean_close() -> None:
    script = Script(
        [
            sse("tick", {"tick": 0, "phase": "LOBBY"}),
            b'event:market\ndata:{"stores":[]}\n\n',
            b"event:heartbeat\ndata:{}\n\n",
        ],
        [sse("tick", {"tick": 3, "phase": "PLAYING"})],
    )
    clock = FakeClock()
    items = run(collect(make_stream(script, clock), 7))
    kinds = [(i.kind.value if isinstance(i, StreamSignal) else i.name) for i in items]
    assert kinds == ["connected", "tick", "market", "heartbeat", "disconnected", "connected", "tick"]
    assert [i.seq for i in items if isinstance(i, StreamEvent)] == [1, 2, 3, 4]
    assert items[1].data == {"tick": 0, "phase": "LOBBY"} and items[-1].data["tick"] == 3
    assert clock.slept == []  # a connection that delivered events is replaced immediately
    req = script.requests[0]
    assert req.headers["x-api-key"] == TEST_KEY and "application/json" in req.headers["accept"]
    assert TEST_KEY not in str(req.url)


def test_stream_handles_chunk_boundaries_and_bad_json() -> None:
    payload = sse("tick", {"tick": 9, "phase": "PLAYING"})
    script = Script(
        [
            payload[:7],
            payload[7:20],
            payload[20:],
            b"event:tick\ndata:{broken\n\n",
            sse("auction", {"roundId": 1}),
        ]
    )
    items = run(collect(make_stream(script, FakeClock()), 3))
    assert [getattr(i, "name", None) for i in items] == [
        None,
        "tick",
        "auction",
    ]  # the broken event is skipped


def test_stream_backs_off_when_opens_fail() -> None:
    script = Script(
        httpx.ConnectError("refused"), httpx.Response(503), [sse("tick", {"tick": 1, "phase": "PLAYING"})]
    )
    clock = FakeClock()
    items = run(collect(make_stream(script, clock), 2))
    assert (
        isinstance(items[0], StreamSignal)
        and items[0].kind is SignalKind.CONNECTED
        and items[0].connection == 3
    )
    assert len(clock.slept) == 2 and 0 < clock.slept[0] <= 0.5 and clock.slept[0] < clock.slept[1] <= 1.0


@pytest.mark.parametrize("status", [429, 500])
def test_stream_respects_the_reconnect_budget_refusal(status: int) -> None:
    """E3: a refused open is 429, or an empty 500 that still carries the budget header."""
    refused = httpx.Response(status, headers={"X-Limit-Budget": "stream_reconnects", "Retry-After": "1"})
    script = Script(refused, [sse("tick", {"tick": 1, "phase": "PLAYING"})])
    clock = FakeClock()
    s = make_settings()
    run(collect(make_stream(script, clock), 2))
    assert clock.slept[0] == s.stream.limit_backoff_s  # not the misleading Retry-After of 1 s
    assert sum(clock.slept) >= s.stream.limit_backoff_s


def test_stream_reports_silence_as_disconnect() -> None:
    script = Script(
        [sse("tick", {"tick": 1, "phase": "PLAYING"}), httpx.ReadTimeout("idle")],
        [sse("tick", {"tick": 2, "phase": "PLAYING"})],
    )
    items = run(collect(make_stream(script, FakeClock()), 4))
    assert (
        isinstance(items[2], StreamSignal)
        and items[2].kind is SignalKind.DISCONNECTED
        and "no data" in items[2].reason
    )


def test_stream_stops_on_rejected_credentials() -> None:
    script = Script(httpx.Response(401, json={"error": "Invalid or missing API key"}))
    with pytest.raises(AuthError):
        run(collect(make_stream(script, FakeClock()), 1))
    assert len(script.requests) == 1  # never hammer the shared failed-authentication budget


def test_stream_throttles_its_own_opens() -> None:
    """Opens that reach the server (here refused with 503) count against its budget: ours stays below."""
    always_down = Script(
        *[httpx.Response(503) for _ in range(12)], [sse("tick", {"tick": 1, "phase": "PLAYING"})]
    )
    clock = FakeClock()
    s = make_settings()
    start = clock.monotonic()
    run(collect(make_stream(always_down, clock), 1))
    elapsed = clock.monotonic() - start
    opens = len(always_down.requests)
    assert opens == 13
    assert opens <= s.stream.opens_burst + s.stream.opens_per_minute / 60.0 * elapsed + 1e-6


def test_an_unreachable_server_is_tried_again_quickly_and_costs_no_open_budget() -> None:
    """Game 13: no TCP connection for 73 s. Every attempt that never reached the server waited for
    our own open budget and an exponential backoff (12 to 15 s a try by the end), so the stream came
    back up to 15 s after the network did, with the auction going on. Such attempts are free for the
    server: try every half second, and keep the budget for the opens it counts."""
    down = [httpx.ConnectError("unreachable") for _ in range(40)] + [httpx.ConnectTimeout("no answer") for _ in range(5)]
    script = Script(*down, [sse("tick", {"tick": 1, "phase": "PLAYING"})])
    clock = FakeClock()
    stream = make_stream(script, clock)
    start = clock.monotonic()
    items = run(collect(stream, 1))
    assert isinstance(items[0], StreamSignal) and items[0].kind is SignalKind.CONNECTED
    assert len(script.requests) == 46
    assert max(clock.slept) <= 0.5 + 1e-9, "never waits longer than the retry interval"
    assert clock.monotonic() - start <= 45 * 0.5 + 1e-6
    assert stream.stats()["open_budget"]["tokens"] >= make_settings().stream.opens_burst - 1, (
        "only the open that reached the server took a token"
    )
