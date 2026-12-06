"""The runtime under the conditions of a real match that the simulator never shows: bids sent
while the cooldown runs, the server out of reach in the middle of an auction, a restart in mid-game.

Time is virtual: :class:`VirtualClock` lets every task run until all of them wait, then moves the
clock to the earliest wake-up, so concurrent sleeps interleave as they do on a real event loop
(``FakeClock`` advances on every sleep, which hides a burst of tasks waking together).
"""

from __future__ import annotations

import asyncio
import heapq
import json
from typing import Any

import httpx
from test_bot_lifecycle import ME, FakeServer, NoStream, Scripted, stream_event

from conftest import make_settings, run
from spicebot.api.client import ApiClient
from spicebot.api.models import AuctionEvent
from spicebot.core.model import Observation, RoundInfo
from spicebot.runtime.bot import LiveBot
from spicebot.util.timeutil import FakeClock

#: Event-loop turns given to the tasks before the virtual clock moves (a request through the
#: mock transport takes a handful).
_SETTLE_TURNS = 200


class VirtualClock(FakeClock):
    def __init__(self) -> None:
        super().__init__()
        self._waiters: list[tuple[float, int, asyncio.Future[None]]] = []
        self._order = 0

    async def sleep(self, seconds: float) -> None:
        self.slept.append(max(0.0, seconds))
        if seconds <= 0:
            await asyncio.sleep(0)
            return
        fut: asyncio.Future[None] = asyncio.get_running_loop().create_future()
        heapq.heappush(self._waiters, (self._mono + seconds, self._order, fut))
        self._order += 1
        await fut

    async def settle(self) -> None:
        for _ in range(_SETTLE_TURNS):
            await asyncio.sleep(0)

    async def drive(self, coro: Any, step_s: float = 0.05) -> Any:
        """Await ``coro`` while moving time forward, for calls whose requests take virtual time."""
        task = asyncio.ensure_future(coro)
        while not task.done():
            await self.run_until(self._mono + step_s)
        return task.result()

    async def run_until(self, until: float) -> None:
        """Run every task, moving time forward wake-up by wake-up, up to ``until`` (monotonic)."""
        while True:
            await self.settle()
            if not self._waiters or self._waiters[0][0] > until:
                self._mono = max(self._mono, until)
                await self.settle()
                return
            at, _, fut = heapq.heappop(self._waiters)
            self._mono = max(self._mono, at)
            if not fut.done():
                fut.set_result(None)


class AuctionServer(FakeServer):
    """One open round and the server's bid rules: the per-team cooldown of ``AuctionBidFilter``
    (an attempt it admits starts the cooldown, a 429 does not) and ``placeBid`` (too low, expired).
    Requests take ``one_way_s`` each way in virtual time."""

    def __init__(self, clock: VirtualClock, *, one_way_s: float) -> None:
        super().__init__("AUCTION")
        for s in self.stores.values():
            s["owner"] = None
        self.clock, self.one_way_s = clock, one_way_s
        self.cooldown_s = self.auction["bidCooldownMs"] / 1000.0
        self.round_id, self.store_name, self.ends_at = 0, "", 0.0
        self.high, self.leader = 0, "Team Beta"
        self.last_admitted: float | None = None
        self.bids: list[dict[str, Any]] = []

    def open_round(self, round_id: int, store_id: int, duration_s: float) -> None:
        self.round_id, self.store_name = round_id, self.stores[store_id]["name"]
        self.ends_at, self.high, self.leader = self.clock.monotonic() + duration_s, 0, "Team Beta"

    def frame(self) -> dict[str, Any]:
        ends_ms = self.clock.wall_ms() + (self.ends_at - self.clock.monotonic()) * 1000.0
        return {
            "roundId": self.round_id,
            "storeName": self.store_name,
            "shelfCapacity": 400,
            "currentHighBid": self.high,
            "currentLeader": self.leader,
            "endsAtEpochMs": int(ends_ms),
            "restricted": False,
            "status": "OPEN" if self.clock.monotonic() < self.ends_at else "CLOSED",
            "zoneNames": [],
            "winOutcome": None,
        }

    def rival_bid(self, amount: int) -> None:
        self.high, self.leader = amount, "Team Beta"

    async def handle(self, request: httpx.Request) -> httpx.Response:
        high_when_sent = self.high
        await self.clock.sleep(self.one_way_s)
        if request.url.path == "/auction/bid":
            response = self._bid(json.loads(request.content))
            self.bids[-1]["high_when_sent"] = high_when_sent
        else:
            response = self(request)
        await self.clock.sleep(self.one_way_s)
        return response

    def _bid(self, body: dict[str, Any]) -> httpx.Response:
        now = self.clock.monotonic()
        record = {"at": now, "amount": body["amount"], "round": body["roundId"]}
        self.bids.append(record)
        if self.last_admitted is not None and now - self.last_admitted < self.cooldown_s:
            record["code"] = "BID_RATE_LIMITED"
            wait_ms = round((self.cooldown_s - (now - self.last_admitted)) * 1000)
            return httpx.Response(
                429,
                headers={"X-Limit-Budget": "auction_bid", "Retry-After": "1"},
                json={"code": "BID_RATE_LIMITED", "error": "Wait", "retryAfterMs": wait_ms},
            )
        self.last_admitted = now
        if now >= self.ends_at:
            record["code"] = "ROUND_EXPIRED"
            return httpx.Response(409, json={"code": "ROUND_EXPIRED", "error": "expired"})
        if body["amount"] <= self.high:
            record["code"] = "BID_TOO_LOW"
            return httpx.Response(400, json={"code": "BID_TOO_LOW", "error": "too low"})
        record["code"] = "OK"
        self.high, self.leader = body["amount"], ME
        return httpx.Response(200, json={"roundId": body["roundId"], "amount": body["amount"]})


class Outbidder(Scripted):
    """Always wants to lead before the final call, and bids high at the final call (as adaptive's
    "at the top" bids and blackout's open bidding do)."""

    def __init__(self, final_raise: int) -> None:
        super().__init__()
        self.final_raise = final_raise

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        if rnd.leader == ME and not final:
            return None
        return rnd.high_bid + (self.final_raise if final else 1)


def auction_bot(server: AuctionServer, agent: Scripted, clock: VirtualClock) -> LiveBot:
    settings = make_settings({"lifecycle": {"forever": False}, "runtime": {"journal": False}})
    api = ApiClient(settings, transport=httpx.MockTransport(server.handle), clock=clock)
    bot = LiveBot(settings, agent, api=api, stream=NoStream(), clock=clock)  # type: ignore[arg-type]
    bot.state.me = ME
    return bot


def play_contested_round(rival_every_s: float, *, one_way_s: float = 0.04) -> tuple[AuctionServer, LiveBot]:
    """A 10 s round in which a rival raises every ``rival_every_s`` until the end, every raise
    reaching us as an auction event; we outbid it before the final call and bid 5,000 more at it."""
    clock = VirtualClock()
    server = AuctionServer(clock, one_way_s=one_way_s)
    bot = auction_bot(server, Outbidder(final_raise=5_000), clock)

    async def scenario() -> None:
        await clock.drive(bot._discover(full=True))
        assert bot.state.auction is not None
        server.open_round(301, 5, bot.state.auction.round_duration_s)
        await bot._on_auction(AuctionEvent.from_json(server.frame()), stream_event(clock, "auction", server.frame()))
        t = clock.monotonic()
        while t + rival_every_s < server.ends_at:
            t += rival_every_s
            await clock.run_until(t)
            server.rival_bid(server.high + 7)
            frame = server.frame()
            await bot._on_auction(AuctionEvent.from_json(frame), stream_event(clock, "auction", frame))
        await clock.run_until(server.ends_at + 1.0)

    run(scenario())
    return server, bot


def test_early_bids_never_burst_and_never_cost_the_final_call() -> None:
    """Game 13, blackout: 52 of 146 bids met HTTP 429 and 51 were below the high bid by the time
    they left, because every auction event started a task that decided, slept out the cooldown and
    sent: those of one cooldown woke together."""
    for rival_every_s in (0.1, 0.25, 0.45, 0.7):
        server, bot = play_contested_round(rival_every_s)
        codes = [b["code"] for b in server.bids]
        assert "BID_RATE_LIMITED" not in codes, (rival_every_s, codes)
        gaps = [b["at"] - a["at"] for a, b in zip(server.bids, server.bids[1:], strict=False)]
        assert min(gaps) >= server.cooldown_s, (rival_every_s, gaps)
        final = [b for b in server.bids if b["amount"] >= 5_000]
        assert len(final) == 1 and final[0]["code"] == "OK", (rival_every_s, server.bids[-3:])
        assert final[0]["at"] < server.ends_at
        assert bot.counters.agent_errors == 0


def test_an_early_bid_is_decided_when_it_leaves_not_before_the_wait() -> None:
    """An amount chosen before the cooldown wait is stale when it leaves (BID_TOO_LOW)."""
    server, _ = play_contested_round(0.1)
    early = [b for b in server.bids if b["amount"] < 5_000]
    assert early, "the strategy did bid before the final call"
    # A rival raise can still land while our bid is on its way (BID_TOO_LOW then), but when it
    # left, every bid was above the high bid of that moment.
    assert all(b["amount"] > b["high_when_sent"] for b in early), server.bids


def test_bids_in_flight_hold_back_the_next_one() -> None:
    """Two bids may never be on their way together: the second would meet a 429 (or worse, be the
    final one). While one is unanswered, the cooldown counts from the moment it left."""
    clock = VirtualClock()
    server = AuctionServer(clock, one_way_s=0.2)
    bot = auction_bot(server, Outbidder(final_raise=5_000), clock)

    async def scenario() -> None:
        await clock.drive(bot._discover(full=True))
        server.open_round(302, 9, 10.0)
        frame = server.frame()
        bot.state.apply_auction(AuctionEvent.from_json(frame))
        first = asyncio.ensure_future(bot._bid(302, final=False, deadline=None))
        await clock.settle()
        assert bot._bids_in_flight == 1
        assert bot._bid_wait_s() > 0.0, "the unanswered bid counts as a running cooldown"
        await clock.run_until(clock.monotonic() + 1.0)
        await first
        assert bot._bids_in_flight == 0

    run(scenario())
    assert [b["code"] for b in server.bids] == ["OK"]
