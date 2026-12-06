"""The live bot against a scripted server: phase transitions however they are learned, a start
in mid-game, a silent or contested stream. Whole games on the real server: tests/integration."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import httpx
import pytest

from conftest import fixture_json, make_settings, run
from spicebot.api.client import ApiClient
from spicebot.api.models import AuctionEvent
from spicebot.api.sse import SignalKind, StreamEvent, StreamSignal
from spicebot.core.model import Action, CancelContract, Observation, RoundInfo, SetPrice, SubmitContract
from spicebot.runtime.bot import LiveBot
from spicebot.runtime.instance_lock import AlreadyRunning, InstanceLock
from spicebot.util.timeutil import FakeClock

ME = "Team Alpha"
OWN = (5, 9)
LIMIT = 6


class FakeServer:
    """Just enough of the game API, with state the test changes between calls."""

    def __init__(self, phase: str, tick: int = 0) -> None:
        base = fixture_json("game_state.json")
        self.phase, self.tick = phase, tick
        self.stores = {s["id"]: {**s, "owner": None, "rating": 3.0, "pricing": None} for s in base["stores"]}
        for sid in OWN:
            self.stores[sid]["owner"] = ME
        self.zones, self.auction = base["zones"], base["auctionSettings"]
        self.stock = dict.fromkeys(OWN, 120)
        self.requests: list[tuple[str, str, Any]] = []

    def sent(self, method: str, prefix: str) -> list[Any]:
        return [body for m, path, body in self.requests if m == method and path.startswith(prefix)]

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path, method = request.url.path, request.method
        body = json.loads(request.content) if request.content else None
        self.requests.append((method, path, body))
        if path == "/teams/me":
            return httpx.Response(200, json={"teamName": ME, "displayName": ME, "balance": 90_000})
        if path == "/game/state":
            state = {
                "phase": self.phase,
                "gameName": "game-1",
                "mapId": 1,
                "auctionSettings": self.auction,
                "tick": self.tick,
                "stores": list(self.stores.values()),
                "zones": self.zones,
            }
            return httpx.Response(200, json=state)
        if path == "/suppliers":
            return httpx.Response(200, json=fixture_json("suppliers.json"))
        if path == "/leaderboard":
            return httpx.Response(200, json=fixture_json("leaderboard.json"))
        if path == "/game/map":
            return httpx.Response(200, json={"mapId": 1, "data": None})
        if path.startswith("/stores/") and method == "GET":
            sid = int(path.rsplit("/", 1)[1])
            sku = {"qualityTier": "STANDARD", "productCategory": "PRODUCE"}
            detail = {
                **self.stores[sid],
                "shelfCapacity": 400,
                "inventory": [{"quantity": self.stock[sid], **sku}] if self.stock.get(sid) else [],
                "pricing": None,
            }
            return httpx.Response(200, json=detail)
        if path == "/contracts" and method == "POST":
            if body["durationTicks"] > LIMIT:
                message = f"Contract duration must not exceed the limit of {LIMIT} ticks"
                return httpx.Response(400, json={"error": message})
            return httpx.Response(200)
        return httpx.Response(200)  # price changes and cancellations


class Scripted:
    name = "scripted"

    def __init__(self, actions: Sequence[Action] = ()) -> None:
        self.script = list(actions)
        self.calls: list[Observation] = []

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        return None

    def actions(self, obs: Observation) -> Sequence[Action]:
        self.calls.append(obs)
        return list(self.script)


class NoStream:
    async def aclose(self) -> None:
        return None


def make_bot(server: FakeServer, agent: Scripted, clock: FakeClock) -> LiveBot:
    settings = make_settings({"lifecycle": {"forever": False}, "runtime": {"journal": False}})
    api = ApiClient(settings, transport=httpx.MockTransport(server), clock=clock)
    bot = LiveBot(settings, agent, api=api, stream=NoStream(), clock=clock)  # type: ignore[arg-type]
    bot.state.me = ME
    return bot


def connected(clock: FakeClock, n: int = 1) -> StreamSignal:
    return StreamSignal(SignalKind.CONNECTED, "", n, clock.monotonic())


def dropped(clock: FakeClock, n: int = 1) -> StreamSignal:
    return StreamSignal(SignalKind.DISCONNECTED, "closed by server", n, clock.monotonic())


def stream_event(clock: FakeClock, name: str, data: Any) -> StreamEvent:
    return StreamEvent(name, data, clock.monotonic(), clock.wall_ms(), 1)


def tick_event(clock: FakeClock, tick: int, phase: str = "PLAYING") -> StreamEvent:
    board = [{"teamName": ME, "score": 100_000, "balance": 90_000, "totalRevenue": 0}]
    return stream_event(clock, "tick", {"tick": tick, "phase": phase, "leaderboard": board})


def test_playing_and_the_end_are_noticed_even_when_learned_by_a_resync() -> None:
    """E10: a bot restarted during the auction saw PLAYING only through a reconnect resync and
    then waited forever for a tick event."""
    server, agent, clock = FakeServer("AUCTION"), Scripted(), FakeClock()
    bot = make_bot(server, agent, clock)

    async def scenario() -> None:
        await bot._discover(full=True)  # started while the auction is running
        assert not bot._playing_started and bot.state.team_count == 4
        server.phase = "PLAYING"
        await bot._on_signal(connected(clock))
        assert bot._playing_started
        assert bot.state.max_contract_duration == LIMIT and bot.state.playing_ticks == 60
        assert len(agent.calls) == 1, "tick 0: first contracts are signed before the first tick"
        server.phase, server.tick = "FINISHED", 60
        await bot._on_signal(connected(clock, 2))
        await bot._poll_state()
        await bot._on_event(tick_event(clock, 60, "FINISHED"))

    run(scenario())
    assert bot.counters.games_finished == 1 and bot._stop, "the end is recorded exactly once"
    probes = [b for b in server.sent("POST", "/contracts") if b["durationTicks"] > LIMIT]
    assert len(probes) == 1


def test_a_finished_game_found_at_startup_is_not_ours_to_report() -> None:
    server, clock = FakeServer("FINISHED", 50), FakeClock()
    bot = make_bot(server, Scripted(), clock)
    run(bot._discover(full=True))
    run(bot._poll_state())
    assert bot.counters.games_finished == 0 and not bot._stop


def test_started_in_mid_game_it_sends_only_prices_until_it_has_seen_its_contracts() -> None:
    plan = [SetPrice(5, 44), SubmitContract(1, 5, 30, 20, 4), CancelContract(77)]
    server, agent, clock = FakeServer("PLAYING", 0), Scripted(plan), FakeClock()
    bot = make_bot(server, agent, clock)
    grace = bot.settings.playing.event_grace_ms / 1000.0

    async def decide_on(tick: int) -> None:
        clock.advance(2.0)  # a realistic tick interval: the bot measures it and derives its deadline
        await bot._on_event(tick_event(clock, tick))
        clock.advance(grace)
        await bot._housekeeping()

    async def scenario() -> None:
        await bot._discover(full=True)
        assert bot._playing_started and bot.state.team_count == 4
        assert agent.calls == [], "at tick 0 an earlier run of ours may already have ordered"
        await decide_on(5)
        assert len(agent.calls) == 1
        assert server.sent("PUT", "/stores/5/pricing") == [
            {"productCategory": "PRODUCE", "qualityTier": "STANDARD", "price": 44}
        ]
        assert [b for b in server.sent("POST", "/contracts") if b["durationTicks"] <= LIMIT] == []
        assert server.sent("DELETE", "/contracts/") == [] and bot.counters.actions_skipped == 2
        # The contracts event arrives: from the next tick on the full plan is carried out.
        await bot._on_event(stream_event(clock, "contracts", {"contracts": []}))
        agent.script[0] = SetPrice(5, 45)
        await decide_on(6)

    run(scenario())
    orders = [b for b in server.sent("POST", "/contracts") if b["durationTicks"] <= LIMIT]
    assert [(b["storeId"], b["quantityPerTick"]) for b in orders] == [(5, 30)]
    assert len(server.sent("DELETE", "/contracts/77")) == 1
    assert bot.counters.agent_errors == 0


def test_the_next_game_is_played_even_if_its_lobby_was_never_seen() -> None:
    """Rounds of a series on a server that gives every game the same name and map: a lobby shorter
    than the poll of the state went unseen, the bot kept the finished game's tick counter and its
    "already playing" flag, and decided nothing for the whole of the next game."""
    server, agent, clock = FakeServer("PLAYING", 0), Scripted([SetPrice(5, 44)]), FakeClock()
    bot = make_bot(server, agent, clock)
    grace = bot.settings.playing.event_grace_ms / 1000.0

    async def decide_on(tick: int) -> None:
        clock.advance(2.0)
        await bot._on_event(tick_event(clock, tick))
        clock.advance(grace)
        await bot._housekeeping()

    async def poll() -> None:
        clock.advance(bot.settings.lifecycle.state_poll_s + 0.1)
        await bot._housekeeping()

    async def scenario() -> int:
        await bot._discover(full=True)
        await decide_on(5)
        server.phase, server.tick = "FINISHED", 60
        await bot._on_event(tick_event(clock, 60, "FINISHED"))
        assert bot.counters.games_finished == 1
        played = len(agent.calls)
        # The next game is published and its auction starts between two polls of the state.
        server.phase, server.tick = "AUCTION", 0
        for sid in OWN:
            server.stores[sid]["owner"] = None
        await poll()
        assert bot.state.generation == 1 and bot.state.tick == 0 and not bot._playing_started
        assert bot.state.my_store_ids() == [] and bot.state.balance == 90_000
        for sid in OWN:
            server.stores[sid]["owner"] = ME
        server.phase = "PLAYING"
        await poll()
        assert bot._playing_started and len(agent.calls) == played + 1, "tick 0 of the new game"
        await decide_on(1)
        await decide_on(2)
        return len(agent.calls) - played

    assert run(scenario()) == 3
    assert bot._decided_tick == 2 and bot.counters.agent_errors == 0


def test_a_silent_stream_does_not_freeze_the_bot(caplog: pytest.LogCaptureFixture) -> None:
    plan = [SetPrice(9, 51), SubmitContract(1, 9, 30, 20, 4)]
    server, agent, clock = FakeServer("PLAYING", 3), Scripted(plan), FakeClock()
    bot = make_bot(server, agent, clock)
    cfg = bot.settings.playing
    silence = cfg.watchdog_ticks * cfg.assumed_tick_ms / 1000.0 + 0.1

    async def scenario() -> None:
        await bot._discover(full=True)
        await bot._housekeeping()
        assert agent.calls == [], "no tick has been announced yet"
        server.tick, server.stock[9] = 9, 37
        clock.advance(silence)
        await bot._housekeeping()  # no tick event ever arrived: the watchdog must still fire
        assert bot.state.tick == 9 and len(agent.calls) == 1
        assert agent.calls[0].own[9].stock == 37, "stock is read per store when the stream is silent"
        assert server.sent("PUT", "/stores/9/pricing")[0]["price"] == 51
        assert [b for b in server.sent("POST", "/contracts") if b["durationTicks"] <= LIMIT] == []
        clock.advance(0.2)
        await bot._housekeeping()
        assert len(agent.calls) == 1, "one decision per tick"
        server.phase, server.tick = "FINISHED", 60
        clock.advance(silence)
        await bot._housekeeping()

    with caplog.at_level(logging.WARNING, logger="spicebot.bot"):
        run(scenario())
    assert bot.counters.games_finished == 1 and bot._stop
    messages = " ".join(r.getMessage() for r in caplog.records)
    assert "tick_watchdog" in messages and "deciding_without_stream" in messages


def test_a_stream_that_keeps_dying_right_after_opening_is_reported(caplog: pytest.LogCaptureFixture) -> None:
    server, clock = FakeServer("LOBBY"), FakeClock()
    bot = make_bot(server, Scripted(), clock)
    cfg = bot.settings.stream

    async def flap(times: int, alive_s: float) -> None:
        for n in range(times):
            await bot._on_signal(connected(clock, n))
            clock.advance(alive_s)
            await bot._on_signal(dropped(clock, n))

    def reports() -> int:
        return sum("stream_contested" in r.getMessage() for r in caplog.records)

    with caplog.at_level(logging.ERROR, logger="spicebot.bot"):
        run(flap(cfg.contested_closes - 1, 0.01))
        assert reports() == 0
        run(flap(1, cfg.contested_window_s + 1))  # one healthy connection clears the suspicion
        run(flap(cfg.contested_closes - 1, 0.01))
        assert reports() == 0
        run(flap(3, 0.01))
        assert reports() == 1, "reported once, not on every further close"


class EarlyBidder(Scripted):
    """Bids whenever it is asked before the final call (as our strategy does for a second store
    when several rounds are open at once)."""

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        return None if final else rnd.high_bid + 10


def test_no_early_bid_when_its_cooldown_would_block_the_decisive_one() -> None:
    server, clock = FakeServer("AUCTION"), FakeClock()
    for sid in OWN:
        server.stores[sid]["owner"] = None
    bot = make_bot(server, EarlyBidder(), clock)

    def frame(round_id: int, store: str, ends_in_s: float) -> StreamEvent:
        data = {
            "roundId": round_id,
            "storeName": store,
            "shelfCapacity": 400,
            "currentHighBid": 100,
            "currentLeader": "Team Beta",
            "endsAtEpochMs": int(clock.wall_ms() + ends_in_s * 1000),
            "restricted": False,
            "status": "OPEN",
            "zoneNames": [],
            "winOutcome": None,
        }
        return stream_event(clock, "auction", data)

    async def scenario() -> None:
        await bot._discover(full=True)
        assert bot.state.auction is not None and bot.state.auction.bid_cooldown_ms == 500
        round_s = bot.state.auction.round_duration_s

        def open_round(round_id: int, store_id: int, ends_in_s: float) -> None:
            ev = frame(round_id, server.stores[store_id]["name"], ends_in_s)
            bot.state.apply_auction(AuctionEvent.from_json(ev.data))
            bot._round_first_seen_ms[round_id] = clock.wall_ms() - (round_s - ends_in_s) * 1000.0

        # Far from the deadline an early bid is fine.
        open_round(1, 5, 8.0)
        await bot._bid(1, final=False, deadline=None)
        assert [b["amount"] for b in server.sent("POST", "/auction/bid")] == [110]
        # 0.6 s before a round ends: cooldown (0.5 s) plus the round trip would overlap the last bid.
        clock.advance(2.0)
        open_round(2, 9, 0.6)
        await bot._bid(2, final=False, deadline=None)
        await bot._bid(1, final=False, deadline=None)  # the other open round is held back too
        assert len(server.sent("POST", "/auction/bid")) == 1

    run(scenario())
    assert bot.counters.bids_accepted == 1 and bot.counters.agent_errors == 0


class NoLeaderboard(FakeServer):
    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/leaderboard":
            self.requests.append((request.method, request.url.path, None))
            return httpx.Response(503)
        return super().__call__(request)


def test_standings_are_read_before_a_decisive_bid_and_their_failure_costs_nothing() -> None:
    """During the auction no tick carries the standings, and they say what cash rivals have left."""
    server, clock = FakeServer("AUCTION"), FakeClock()
    bot = make_bot(server, Scripted(), clock)

    async def scenario(bot: LiveBot) -> None:
        await bot._discover(full=True)
        assert bot.state.standings == ()
        soon = clock.monotonic() + 1.0
        await asyncio.gather(bot._refresh_before_bid(soon), bot._refresh_standings(soon))

    run(scenario(bot))
    board = fixture_json("leaderboard.json")
    assert [(s.team, s.balance) for s in bot.state.standings] == [
        (e["teamName"], e["balance"]) for e in board
    ]
    assert bot.state.balance == 90_000, "our own cash was refreshed in the same step"

    broken = NoLeaderboard("AUCTION")
    other = make_bot(broken, Scripted(), FakeClock())
    run(scenario(other))
    assert other.state.standings == () and other.state.balance == 90_000
    assert broken.sent("GET", "/leaderboard"), "it was asked for"
    assert other.counters.agent_errors == 0


class FinalBidder(Scripted):
    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        return rnd.high_bid + 10 if final else None


def _decisive_bid_requests(
    bid_connection: bool, bid_warm_ms: float | None = None
) -> tuple[list[tuple[float, str, str]], float, LiveBot]:
    """(seconds before the round's end, method, path) of every request of one round, from its
    opening to its decisive bid; the seconds before the end at which the bid left; the bot."""
    server, clock = FakeServer("AUCTION"), FakeClock()
    for sid in OWN:
        server.stores[sid]["owner"] = None
    auction: dict[str, Any] = {"bid_connection": bid_connection}
    if bid_warm_ms is not None:
        auction["bid_warm_ms"] = bid_warm_ms
    settings = make_settings({"lifecycle": {"forever": False}, "runtime": {"journal": False}, "auction": auction})
    api = ApiClient(settings, transport=httpx.MockTransport(server), clock=clock)
    bot = LiveBot(settings, FinalBidder(), api=api, stream=NoStream(), clock=clock)  # type: ignore[arg-type]
    bot.state.me = ME
    ends_in_s = 8.0
    at: list[float] = []
    seen = server.__call__

    def timed(request: httpx.Request) -> httpx.Response:
        at.append(clock.monotonic())
        return seen(request)

    async def scenario() -> float:
        await bot._discover(full=True)
        assert bot.state.auction is not None
        end = clock.monotonic() + ends_in_s
        data = {
            "roundId": 1,
            "storeName": server.stores[5]["name"],
            "shelfCapacity": 400,
            "currentHighBid": 100,
            "currentLeader": "Team Beta",
            "endsAtEpochMs": int(clock.wall_ms() + ends_in_s * 1000),
            "restricted": False,
            "status": "OPEN",
            "zoneNames": [],
            "winOutcome": None,
        }
        bot.state.apply_auction(AuctionEvent.from_json(data))
        bot._round_first_seen_ms[1] = clock.wall_ms() - (bot.state.auction.round_duration_s - ends_in_s) * 1000.0
        del server.requests[:]
        api._http._transport = httpx.MockTransport(timed)  # type: ignore[attr-defined]
        if api._bid_http is not None:
            api._bid_http._transport = httpx.MockTransport(timed)  # type: ignore[attr-defined]
        await bot._play_round(1)
        for _ in range(5):
            await asyncio.sleep(0)
        return end

    end = run(scenario())
    rows = [(round(end - t, 3), m, path) for t, (m, path, _) in zip(at, server.requests, strict=True)]
    bids = [before for before, m, path in rows if (m, path) == ("POST", "/auction/bid")]
    assert len(bids) == 1 and bot.counters.bids_accepted == 1 and bot.counters.agent_errors == 0
    return rows, bids[0], bot


def test_the_decisive_bid_is_prepared_as_before_while_bids_share_the_pool() -> None:
    rows, bid_at, bot = _decisive_bid_requests(bid_connection=False)
    cfg = bot.settings.auction
    refresh_at = round(bid_at + cfg.prewarm_ms / 1000.0, 3)
    assert sorted(rows[:-1]) == sorted(
        [(refresh_at, "GET", "/game/state"), (refresh_at, "GET", "/teams/me"), (refresh_at, "GET", "/leaderboard")]
    )
    assert rows[-1] == (bid_at, "POST", "/auction/bid")


def test_with_a_connection_of_its_own_the_decisive_bid_has_it_warmed_before_the_refresh() -> None:
    rows, bid_at, bot = _decisive_bid_requests(bid_connection=True)
    cfg = bot.settings.auction
    assert cfg.bid_warm_ms > cfg.prewarm_ms
    warm_at = round(bid_at + cfg.bid_warm_ms / 1000.0, 3)
    refresh_at = round(bid_at + cfg.prewarm_ms / 1000.0, 3)
    assert rows[0] == (warm_at, "GET", "/teams/me"), "first, and alone: the light read on the bids' connection"
    assert sorted(rows[1:-1]) == sorted(
        [(refresh_at, "GET", "/game/state"), (refresh_at, "GET", "/teams/me"), (refresh_at, "GET", "/leaderboard")]
    )
    assert rows[-1] == (bid_at, "POST", "/auction/bid"), "the bid leaves when it did before"
    plain, plain_bid_at, _ = _decisive_bid_requests(bid_connection=False)
    assert bid_at == plain_bid_at and sorted(rows[1:]) == sorted(plain), "everything else is as without it"


def test_a_warming_lead_shorter_than_the_refresh_still_warms_the_connection_no_later_than_it() -> None:
    rows, bid_at, bot = _decisive_bid_requests(bid_connection=True, bid_warm_ms=100.0)
    refresh_at = round(bid_at + bot.settings.auction.prewarm_ms / 1000.0, 3)
    assert rows[0] == (refresh_at, "GET", "/teams/me") and len(rows) == 5, "warmed with the refresh, not after it"
    assert rows[-1] == (bid_at, "POST", "/auction/bid")


def test_only_one_bot_per_server_and_key_on_this_machine(tmp_path: Path) -> None:
    first = InstanceLock("http://game.test", "secret-key", tmp_path)
    second = InstanceLock("http://game.test", "secret-key", tmp_path)
    other_key = InstanceLock("http://game.test", "another-key", tmp_path)
    first.acquire()
    with pytest.raises(AlreadyRunning) as raised:
        second.acquire()
    assert raised.value.holder.isdigit() and "already running" in str(raised.value)
    other_key.acquire()  # a different team key is a different bot
    first.release()
    with second:  # released locks can be taken again (a restart after a crash)
        pass
    other_key.release()
    assert "secret-key" not in first.path.name and first.path != other_key.path
