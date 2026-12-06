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
from test_bot_lifecycle import ME, OWN, FakeServer, NoStream, Scripted, stream_event

from conftest import fixture_json, make_settings, run
from spicebot.api import contract as c
from spicebot.api.client import ApiClient
from spicebot.api.models import AuctionEvent, GameStateSnapshot
from spicebot.api.sse import SignalKind, StreamSignal
from spicebot.core.model import Observation, RoundInfo, SetPrice, SubmitContract
from spicebot.runtime.bot import LiveBot
from spicebot.runtime.state import GameState
from spicebot.util.timeutil import FakeClock

OWN_STORE = OWN[0]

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


# --------------------------------------------------------------------------- missed auction rounds


def auction_state() -> GameState:
    settings = make_settings()
    st = GameState(settings.overrides, settings.priors)
    snap = {**fixture_json("game_state.json"), "phase": "AUCTION", "gameName": "game-1"}
    for s in snap["stores"]:
        s["owner"] = None
    st.apply_state(GameStateSnapshot.from_json(snap))
    st.me = ME
    return st


def round_frame(st: GameState, round_id: int, store_id: int, *, ends_ms: float, status: str = "OPEN",
                high: int = 100) -> AuctionEvent:
    return AuctionEvent.from_json({
        "roundId": round_id, "storeName": st.stores[store_id].name, "shelfCapacity": 400,
        "currentHighBid": high, "currentLeader": "Team Beta", "endsAtEpochMs": int(ends_ms),
        "restricted": False, "status": status, "zoneNames": [], "winOutcome": None,
    })


T0 = 1_800_000_000_000.0
ROUND_MS = 10_000.0


def test_a_round_that_closed_while_the_stream_was_down_is_not_left_open() -> None:
    """SEQUENTIAL. Round 301 was open when the stream went down; it closed and 302, 303 came and
    went unseen; the snapshot after the reconnect shows 304. Before: 301 stayed open for the rest of
    the auction (two rounds open in a sequential auction: the strategies' parallel-auction rules,
    and every early bid held back by a deadline long past) and three closed rounds were not counted."""
    st = auction_state()
    st.apply_auction(round_frame(st, 300, 1, ends_ms=T0, status="CLOSED", high=900))
    st.apply_auction(round_frame(st, 301, 2, ends_ms=T0 + ROUND_MS + 250))
    assert st.rounds_closed() == 1 and list(st.open_rounds) == [301]
    st.apply_auction(round_frame(st, 304, 5, ends_ms=T0 + 4 * (ROUND_MS + 250)))
    obs = st.observation()
    assert [r.round_id for r in obs.open_rounds] == [304]
    assert obs.rounds_closed == 4, "300 seen closing, 301 closed unseen, 302 and 303 never seen"
    assert obs.closing_prices == {1: 900}, "no closing price is made up for the rounds missed"
    assert 2 in obs.auctioned_store_ids
    # A late OPEN frame of the missed round does not bring it back.
    assert st.apply_auction(round_frame(st, 301, 2, ends_ms=T0 + ROUND_MS + 250)) is None
    assert list(st.open_rounds) == [304]


def test_rounds_of_one_parallel_lot_close_in_any_order_without_being_counted_twice() -> None:
    st = auction_state()
    lot1 = T0 + ROUND_MS
    for rid, sid in ((401, 1), (402, 2), (403, 3)):
        st.apply_auction(round_frame(st, rid, sid, ends_ms=lot1))
    assert st.rounds_closed() == 0 and len(st.open_rounds) == 3
    st.apply_auction(round_frame(st, 402, 2, ends_ms=lot1, status="CLOSED"))
    assert st.rounds_closed() == 1, "401 and 403 are still open, not skipped"
    for rid, sid in ((403, 3), (401, 1)):
        st.apply_auction(round_frame(st, rid, sid, ends_ms=lot1, status="CLOSED"))
    lot2 = lot1 + ROUND_MS + 250
    st.apply_auction(round_frame(st, 405, 5, ends_ms=lot2))  # 404 of the same lot arrives after 405
    assert st.rounds_closed() == 3
    st.apply_auction(round_frame(st, 404, 4, ends_ms=lot2))
    assert st.rounds_closed() == 3 and sorted(st.open_rounds) == [404, 405]
    # The stream drops; lot 2 closes unseen; lot 3 is in the snapshot.
    st.apply_auction(round_frame(st, 407, 6, ends_ms=lot2 + ROUND_MS + 250))
    assert sorted(st.open_rounds) == [407]
    # 406 may be a round of lot 3 whose frame is still to come: not counted yet.
    assert st.rounds_closed() == 5, "404 and 405 closed unseen"
    st.apply_auction(round_frame(st, 407, 6, ends_ms=lot2 + ROUND_MS + 250, status="CLOSED"))
    assert st.rounds_closed() == 7, "406 was skipped below a closed round: it closed too"


def test_the_count_of_closed_rounds_never_falls_and_sold_stores_bound_it() -> None:
    st = auction_state()
    st.stores[7].owner, st.stores[8].owner = "Team Beta", "Team Gamma"
    assert st.rounds_closed() == 2, "two stores have an owner: at least two rounds closed"
    st.stores[7].owner = None  # a store given back cannot reopen a round
    assert st.rounds_closed() == 2


def test_rounds_missed_before_the_first_one_seen_are_estimated_after_a_reconnect() -> None:
    """Game 13: lobby last seen at 01:50:18, stream back at 01:51:33, the first frame is round 7,
    opened at 01:51:24 (rounds of 10 s): six rounds missed, which the count must include."""
    clock = VirtualClock()
    server = AuctionServer(clock, one_way_s=0.0)
    server.phase = "LOBBY"
    bot = auction_bot(server, Scripted(), clock)

    async def scenario() -> None:
        await clock.drive(bot._discover(full=True))
        assert bot._lobby_seen_wall_ms is not None
        # The Date headers of the lobby's requests (none from this fake server) align the clocks.
        bot.api.clock_sync.observe_date_header(clock.wall_ms(), clock.wall_ms(), int(clock.wall_ms() // 1000))
        clock.advance(75.0)  # away: 75 s without a word from the server
        server.phase = "AUCTION"
        await clock.drive(bot._on_signal(StreamSignal(SignalKind.CONNECTED, "open", 2, clock.monotonic())))
        server.open_round(287, 5, 10.0)
        server.ends_at -= 9.0  # it opened 9 s ago: 66 s after we last saw the lobby
        frame = server.frame()
        await clock.drive(bot._on_auction(AuctionEvent.from_json(frame), stream_event(clock, "auction", frame)))

    run(scenario())
    assert bot.state.rounds_missed_before == 6
    assert bot.state.observation().rounds_closed == 6
    # Without a clock estimate the round is taken to have started when its frame arrived: the
    # count can then be one too high (earlier urgency), never too low.


def test_an_auction_seen_from_its_start_counts_no_missed_round() -> None:
    clock = VirtualClock()
    server = AuctionServer(clock, one_way_s=0.0)
    server.phase = "LOBBY"
    bot = auction_bot(server, Scripted(), clock)

    async def scenario() -> None:
        await clock.drive(bot._discover(full=True))
        clock.advance(25.0)  # a long lobby, then the first round's frame, no reconnect between
        server.phase = "AUCTION"
        server.open_round(281, 5, 10.0)
        frame = server.frame()
        await clock.drive(bot._on_auction(AuctionEvent.from_json(frame), stream_event(clock, "auction", frame)))

    run(scenario())
    assert bot.state.rounds_missed_before == 0 and bot.state.observation().rounds_closed == 0


# --------------------------------------------------------------------------- overlapping decisions


def test_orders_the_agent_cannot_see_yet_are_not_ordered_again() -> None:
    """Live run R1, game 1: the orders of tick 0 took 425 ms on a loaded server; the decision of
    tick 1 ran meanwhile, did not see them (no contracts event showed them yet) and sent the same
    three orders again (one accepted twice, two refused for want of cash)."""
    clock = VirtualClock()
    server = AuctionServer(clock, one_way_s=0.2)  # 400 ms an answer
    server.phase = "PLAYING"
    order = SubmitContract(supplier_id=1, store_id=OWN_STORE, qty=10, price=19, duration=6)
    agent = Scripted([order, SetPrice(OWN_STORE, 40)])
    bot = auction_bot(server, agent, clock)
    for s in server.stores.values():
        s["owner"] = None
    server.stores[OWN_STORE]["owner"] = ME

    def orders() -> int:  # the contract-length probe of the start of PLAYING is not an order
        return sum(1 for b in server.sent("POST", "/contracts") if b["quantityPerTick"] == order.qty)

    async def scenario() -> None:
        await clock.drive(bot._discover(full=True))
        bot.state.balance = 90_000
        bot.state.phase = c.PHASE_PLAYING
        first = asyncio.ensure_future(bot._act(deadline=None))  # tick 0, from _begin_playing
        await clock.run_until(clock.monotonic() + 0.1)
        bot.state.tick, bot._contracts_tick = 1, 1  # tick 1 and its contracts event arrive
        await clock.drive(bot._act(deadline=None))  # the orders of tick 0 are still on their way
        await clock.drive(first)
        assert orders() == 1, "ordered once"
        await clock.drive(bot._act(deadline=None))  # still tick 1: the order was accepted during it
        assert orders() == 1
        bot.state.tick, bot._contracts_tick = 2, 2  # the contracts event of tick 2 shows the order
        await clock.drive(bot._act(deadline=None))
        assert orders() == 2, "the next order goes out as usual"

    run(scenario())
    prices = server.sent("PUT", "/stores/")
    assert prices, "prices were never held back"
    assert bot.counters.actions_rejected == 0


def test_a_reconnected_stream_closes_the_circuit_breaker_at_once() -> None:
    """After an outage the REST breaker is open (every failed attempt counted) and would refuse
    every request, the final bid of the round shown by the reconnect snapshot too, for up to
    breaker.open_s. The stream reaching the server is proof enough that the network is back."""
    clock = VirtualClock()
    server = AuctionServer(clock, one_way_s=0.01)
    bot = auction_bot(server, Outbidder(final_raise=5_000), clock)

    async def scenario() -> None:
        await clock.drive(bot._discover(full=True))
        bot.api.clock_sync.observe_date_header(clock.wall_ms(), clock.wall_ms(), int(clock.wall_ms() // 1000))
        for _ in range(bot.settings.breaker.failure_threshold):
            bot.api._breaker.record_failure()  # the outage
        assert not bot.api._breaker.allow()
        await clock.drive(bot._on_signal(StreamSignal(SignalKind.CONNECTED, "open", 2, clock.monotonic())))
        server.open_round(310, 9, 10.0)
        server.ends_at -= 9.0  # it opened 9 s ago: its final call is due well within open_s
        frame = server.frame()
        await clock.drive(bot._on_auction(AuctionEvent.from_json(frame), stream_event(clock, "auction", frame)))
        await clock.run_until(server.ends_at + 0.5)

    run(scenario())
    final = [b for b in server.bids if b["amount"] >= 5_000]
    assert len(final) == 1 and final[0]["code"] == "OK", server.bids


def test_the_end_of_an_auction_is_recognised_after_rounds_were_missed() -> None:
    st = auction_state()
    n = st.stores_total
    first = 500
    st.apply_auction(round_frame(st, first, 1, ends_ms=T0, status="CLOSED"))
    # The stream was down for rounds first+1 .. first+n-2; the last round is seen open, then closed.
    last_ends = T0 + (n - 1) * (ROUND_MS + 250)
    st.apply_auction(round_frame(st, first + n - 1, 2, ends_ms=last_ends))
    assert not st.auction_complete
    st.apply_auction(round_frame(st, first + n - 1, 2, ends_ms=last_ends, status="CLOSED"))
    assert st.rounds_closed() == n
    assert st.auction_complete, "before: only 2 of the stores were known to be auctioned"


def test_the_first_contracts_are_sized_with_the_cash_left_after_the_last_round() -> None:
    """V4D: the bot won the auction's last round, found PLAYING by its state poll before that round's
    CLOSED frame, and sized its tick-0 orders with the cash from before paying for the store: the
    server refused all three."""
    from test_bot_lifecycle import make_bot

    server, clock = FakeServer("AUCTION"), FakeClock()
    order = SubmitContract(supplier_id=1, store_id=OWN_STORE, qty=100, price=20, duration=50)  # 100,000
    bot = make_bot(server, Scripted([order]), clock)

    async def scenario() -> None:
        await bot._discover(full=True)
        bot.state.balance = 150_000  # what we held before paying for the last store
        server.phase = "PLAYING"  # the server says 90,000 now
        await bot._poll_state(in_order=True)

    run(scenario())
    assert not [b for b in server.sent("POST", "/contracts") if b["quantityPerTick"] == order.qty]
    assert bot.state.balance == 90_000 and bot.counters.actions_skipped >= 1
