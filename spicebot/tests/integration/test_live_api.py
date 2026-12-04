"""End-to-end check of ApiClient and EventStream against the organizers' real server (local profile).

Run with the server up:  uv run pytest -m integration
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Any

import pytest

from conftest import make_settings
from spicebot.api import contract as c
from spicebot.api.client import ApiClient
from spicebot.api.errors import Conflict, RateLimited, Rejected
from spicebot.api.models import AuctionEvent, ContractsEvent, MarketEvent, TickEvent
from spicebot.api.sse import EventStream, SignalKind, StreamEvent, StreamSignal
from spicebot.runtime.health import smoke_check
from spicebot.tools.local_organizer import URL, Organizer, server_available

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not server_available(), reason=f"no game server at {URL}"),
]

SKU = ("PRODUCE", "STANDARD")


class Inbox:
    """Pumps the stream into a queue so the test can await specific events with timeouts."""

    def __init__(self, stream: EventStream) -> None:
        self.items: list[StreamEvent | StreamSignal] = []
        self._cond = asyncio.Condition()
        self._task = asyncio.ensure_future(self._pump(stream))

    async def _pump(self, stream: EventStream) -> None:
        async for item in stream:
            async with self._cond:
                self.items.append(item)
                self._cond.notify_all()

    async def wait(self, predicate: Any, timeout: float = 15.0, start: int = 0) -> tuple[int, Any]:
        async def scan() -> tuple[int, Any]:
            i = start
            async with self._cond:
                while True:
                    while i < len(self.items):
                        if predicate(self.items[i]):
                            return i, self.items[i]
                        i += 1
                    await self._cond.wait()

        return await asyncio.wait_for(scan(), timeout)

    def stop(self) -> None:
        self._task.cancel()


def is_event(name: str, cond: Any = lambda d: True) -> Any:
    return lambda it: isinstance(it, StreamEvent) and it.name == name and cond(it.data)


async def scenario() -> AsyncIterator[str]:
    org = Organizer()
    org.stop_running_games()
    us, rival = org.create_teams(2)
    map_id = org.upload_map(
        stores={"North Post": 300, "South Post": 200, "East Post": 250},
        zones={"Upper": (300, ["North Post", "East Post"]), "Lower": (200, ["South Post", "East Post"])},
        suppliers={"Cheap Drill": (10, 400), "Dear Drill": (14, 900)},
    )
    game_id = org.new_game(
        [us.id, rival.id], map_id=map_id, playing_ticks=20, tick_interval_ms=500, auction_round_s=2
    )
    settings = make_settings(env={"SPICEBOT_URL": URL, "SPICEBOT_API_KEY": us.api_key})
    api = ApiClient(settings)
    stream = EventStream(settings)
    inbox = Inbox(stream)
    try:
        # ---- LOBBY ----
        report = await smoke_check(settings, latency_samples=3, check_stream=False)
        assert report["ok"], report
        assert (
            report["game"]["phase"] == c.PHASE_LOBBY
            and report["game"]["stores"] == 3
            and report["game"]["lobby_teams"] == 2
        )
        assert report["game"]["stores_per_team_slot"] == 0.75  # 3 stores for 2 teams x 2 slots
        assert report["map"]["zone_membership_available"] is False  # no geometry on this map
        assert report["game"]["zone_stores_published"] is True  # but the state lists every zone's stores
        me = await api.get_me()
        assert me.team_name == us.name and me.balance == 0  # balances are assigned when the auction starts
        _, first = await inbox.wait(lambda it: isinstance(it, StreamSignal))
        assert first.kind is SignalKind.CONNECTED
        _, snap = await inbox.wait(is_event(c.EVENT_TICK))
        assert TickEvent.from_json(snap.data).phase == c.PHASE_LOBBY
        state = await api.get_state()
        assert state.auction is not None and state.auction.round_duration_s == 2
        api.set_bid_cooldown_ms(state.auction.bid_cooldown_ms)
        store_ids = {s.name: s.id for s in state.stores}
        yield "lobby"

        # ---- AUCTION ----
        org.start_auction(game_id)
        won: dict[str, int] = {}
        seen_rounds: set[int] = set()
        cursor = 0
        for round_no in range(3):
            cursor, ev = await inbox.wait(
                is_event(
                    c.EVENT_AUCTION, lambda d: d["status"] == c.ROUND_OPEN and d["roundId"] not in seen_rounds
                ),
                start=cursor,
            )
            a = AuctionEvent.from_json(ev.data)
            seen_rounds.add(a.round_id)
            assert a.zone_names and a.shelf_capacity in (200, 250, 300)
            if round_no == 0:
                await api.place_bid(a.round_id, 700)
                with pytest.raises(RateLimited) as limited:  # immediate second attempt hits the cooldown
                    await api.place_bid(a.round_id, 800)
                assert (
                    limited.value.code == c.CODE_BID_RATE_LIMITED and 0 < limited.value.retry_after_s <= 0.5
                )
                assert limited.value.budget == c.BUDGET_AUCTION_BID
                await asyncio.sleep(api.bid_cooldown_remaining_s() + 0.02)
                with pytest.raises(Conflict) as leading:
                    await api.place_bid(a.round_id, 800)
                assert leading.value.code == c.CODE_ALREADY_LEADING
                won[a.store_name] = 700
            elif round_no == 1:
                await asyncio.sleep(api.bid_cooldown_remaining_s() + 0.02)
                with pytest.raises(Rejected) as poor:
                    await api.place_bid(a.round_id, state.auction.starting_balance + 1)
                assert poor.value.code == c.CODE_INSUFFICIENT_FUNDS
            cursor, closed = await inbox.wait(
                is_event(
                    c.EVENT_AUCTION,
                    lambda d, rid=a.round_id: d["status"] == c.ROUND_CLOSED and d["roundId"] == rid,
                ),
                start=cursor,
            )
            outcome = AuctionEvent.from_json(closed.data).win_outcome
            assert outcome == (c.WIN_HIGH_BIDDER if round_no == 0 else c.WIN_NO_BIDS)
        my_store_name = next(iter(won))
        my_store = store_ids[my_store_name]
        await api.set_price(my_store, SKU, 1_000_000)  # allowed during AUCTION on an owned store
        yield "auction"

        # ---- PLAYING ----
        for _ in range(200):
            state = await api.get_state()
            if state.phase == c.PHASE_PLAYING:
                break
            await asyncio.sleep(0.02)
        assert state.phase == c.PHASE_PLAYING
        assert {s.name: s.owner for s in state.stores}[my_store_name] == us.name
        assert (await api.get_me()).balance == 100_000 - 700
        suppliers = await api.get_suppliers()
        cheap = min(suppliers, key=lambda s: s.price_per_unit)
        with pytest.raises(
            Rejected, match=r"limit of 2 ticks"
        ):  # floor(20 * 0.1): the probe that reveals game length
            await api.submit_contract(
                supplier_id=cheap.id,
                store_id=my_store,
                quantity_per_tick=1,
                offered_price=cheap.price_per_unit,
                duration_ticks=99_999,
            )
        with pytest.raises(Rejected, match="listed price"):
            await api.submit_contract(
                supplier_id=cheap.id,
                store_id=my_store,
                quantity_per_tick=1,
                offered_price=cheap.price_per_unit - 1,
                duration_ticks=2,
            )
        await api.submit_contract(
            supplier_id=cheap.id,
            store_id=my_store,
            quantity_per_tick=50,
            offered_price=cheap.price_per_unit,
            duration_ticks=2,
        )
        await api.submit_contract(
            supplier_id=cheap.id,
            store_id=my_store,
            quantity_per_tick=30,
            offered_price=cheap.price_per_unit + 1,
            duration_ticks=2,
        )
        assert (await api.get_me()).balance == 100_000 - 700 - 50 * 10 * 2 - 30 * 11 * 2
        await api.set_price(my_store, SKU, 25)
        cursor, ev = await inbox.wait(
            is_event(c.EVENT_CONTRACTS, lambda d: len(d["contracts"]) == 2), start=cursor
        )
        contracts = ContractsEvent.from_json(ev.data).contracts
        assert {k.quantity_per_tick for k in contracts} == {50, 30}
        victim = next(k for k in contracts if k.quantity_per_tick == 30)
        await api.cancel_contract(victim.contract_id)
        with pytest.raises(Conflict, match="already CANCELLED"):
            await api.cancel_contract(victim.contract_id)
        cursor, ev = await inbox.wait(
            is_event(c.EVENT_CONTRACTS, lambda d: victim.contract_id in d.get("cancelled", [])), start=cursor
        )
        cursor, ev = await inbox.wait(
            is_event(
                c.EVENT_MARKET,
                lambda d: any(s["usedShelfSpace"] > 0 or s["rating"] != 3.0 for s in d["stores"]),
            ),
            start=cursor,
        )
        assert MarketEvent.from_json(ev.data).stores[0].store_id == my_store
        yield "playing"

        # ---- FINISHED ----
        cursor, ev = await inbox.wait(
            is_event(c.EVENT_TICK, lambda d: d["phase"] == c.PHASE_FINISHED), timeout=30, start=cursor
        )
        final = TickEvent.from_json(ev.data)
        assert final.tick == 20
        ours = next(e for e in final.leaderboard if e.team_name == us.name)
        theirs = next(e for e in final.leaderboard if e.team_name == rival.name)
        assert ours.classification is None and ours.total_revenue > 0
        assert theirs.classification == c.CLASS_DNS and theirs.score == 100_000  # never identified, never bid
        with pytest.raises(Conflict) as late:
            await api.set_price(my_store, SKU, 30)
        assert late.value.code == c.CODE_WRONG_PHASE
        board = await api.get_leaderboard()
        assert {e.team_name: e.score for e in board}[us.name] == ours.score  # frozen final leaderboard
        stats = api.stats()
        assert stats["breaker"]["state"] == "closed" and stats["counts"].get("transport_error", 0) == 0
        yield "finished"
    finally:
        inbox.stop()
        await stream.aclose()
        await api.aclose()
        org.close()


def test_full_game_against_the_real_server() -> None:
    async def go() -> list[str]:
        return [stage async for stage in scenario()]

    assert asyncio.run(go()) == ["lobby", "auction", "playing", "finished"]
