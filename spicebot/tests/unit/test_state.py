"""GameState: assembling an observation from separate server messages."""

from __future__ import annotations

from typing import Any

import pytest

from conftest import fixture_json, make_settings
from spicebot.api.models import (
    AuctionEvent,
    ContractsEvent,
    GameStateSnapshot,
    LeaderboardEntry,
    MapData,
    MarketEvent,
    StoreDetail,
    SupplierInfo,
    TickEvent,
    ZoneStatsEvent,
)
from spicebot.config import GameParamValues
from spicebot.runtime.state import GameState, IncompleteBeliefs, beliefs_from


def fresh(me: str = "Team Alpha", **env: str) -> GameState:
    s = make_settings(env=env)
    st = GameState(s.overrides, s.priors)
    st.me = me
    return st


def lobby_state(**changes: Any) -> GameStateSnapshot:
    raw = fixture_json("game_state.json")
    raw.update({"phase": "LOBBY", "gameName": "g1", "tick": 0, **changes})
    for store in raw["stores"]:
        store["owner"] = None
    return GameStateSnapshot.from_json(raw)


def test_beliefs_prefer_announced_values_and_never_invent() -> None:
    s = make_settings(env={"SPICEBOT_OVERRIDES__DEMAND_PER_CUSTOMER": "1.66"})
    params = beliefs_from(s.overrides, s.priors)
    assert params.demand_per_customer == 1.66 and params.demand_elasticity_k == s.priors.demand_elasticity_k
    with pytest.raises(IncompleteBeliefs, match="demand_elasticity_k"):
        beliefs_from(GameParamValues(), GameParamValues(demand_per_customer=1.5))


def test_snapshot_then_events_build_a_complete_observation(sse_events: dict[str, Any]) -> None:
    st = fresh()
    assert st.apply_state(lobby_state()) is False
    st.apply_suppliers(tuple(SupplierInfo.from_json(x) for x in fixture_json("suppliers.json")))
    assert len(st.stores) == 24 and st.auction is not None and st.sku == ("PRODUCE", "STANDARD")
    obs = st.observation()
    assert (
        obs.me == "Team Alpha"
        and obs.own == {}
        and obs.max_contract_duration is None
        and obs.playing_ticks is None
    )
    assert all(s.zone_ids is None and s.capacity is None for s in obs.stores.values())
    assert round(obs.wholesale_mean, 3) == 21.857

    rnd = st.apply_auction(AuctionEvent.from_json(sse_events["auction_open"]))
    assert rnd is not None and rnd.store_id == st.store_id("Sandfire Exchange") and rnd.high_bid == 0
    learned = st.observation().stores[rnd.store_id]
    assert learned.capacity == 440 and learned.zone_ids == (st.zone_id("Sandsong Ridge"),)
    assert st.observation().open_rounds == (rnd,)

    closed = dict(
        sse_events["auction_open"],
        status="CLOSED",
        currentHighBid=700,
        currentLeader="Team Alpha",
        winOutcome="HIGH_BIDDER",
    )
    assert st.apply_auction(AuctionEvent.from_json(closed)) is None
    assert (
        st.apply_auction(AuctionEvent.from_json(sse_events["auction_open"])) is None
    )  # stale OPEN frame is ignored
    obs = st.observation()
    assert obs.open_rounds == () and obs.rounds_closed == 1 and obs.auctioned_store_ids == {rnd.store_id}
    assert not st.auction_complete


def test_playing_events_update_cash_stock_contracts_and_membership(sse_events: dict[str, Any]) -> None:
    st = fresh()
    st.apply_state(lobby_state())
    st.apply_suppliers(tuple(SupplierInfo.from_json(x) for x in fixture_json("suppliers.json")))
    st.apply_tick(TickEvent.from_json(sse_events["tick"]))
    assert (st.phase, st.tick, st.balance, st.team_count) == ("PLAYING", 1, 87200, 2)
    st.apply_market(MarketEvent.from_json(sse_events["market"]))
    st.apply_contracts(ContractsEvent.from_json(sse_events["contracts"]))
    st.apply_zone_stats(ZoneStatsEvent.from_json(sse_events["zone_stats"]))
    st.note_price_set(9, 40)
    obs = st.observation()
    assert (
        obs.my_store_ids == (6, 9)
        and obs.own[9].stock == 72
        and obs.own[9].price == 40
        and obs.own[6].price is None
    )
    assert [c.status for c in obs.contracts] == ["QUEUED", "ACTIVE"] and obs.contracts[0].id == 2
    zone = obs.zones[3]
    assert zone.complete and zone.store_ids == (6, 20) and obs.stores[6].zone_ids == (3,)
    assert obs.standings[1].classification == "DNQ"
    st.apply_contracts(ContractsEvent.from_json(sse_events["contracts_empty"]))
    assert st.observation().contracts == ()  # the event is the whole truth, not a patch


def listed_state(membership: dict[int, list[int]] | None = None, **changes: Any) -> GameStateSnapshot:
    """The recorded state as a server that lists every zone's stores answers (``zones[].storeIds``,
    added by the organizers on 2026-12-04). Unless given, stores are dealt to the zones in turn and
    the first store also serves the last zone."""
    raw = fixture_json("game_state.json")
    raw.update({"phase": "LOBBY", "gameName": "g1", "tick": 0, **changes})
    store_ids = [s["id"] for s in raw["stores"]]
    zone_ids = [z["id"] for z in raw["zones"]]
    if membership is None:
        membership = {z: store_ids[i :: len(zone_ids)] for i, z in enumerate(zone_ids)}
        membership[zone_ids[-1]] = [*membership[zone_ids[-1]], store_ids[0]]
    for store in raw["stores"]:
        store["owner"] = None
    for zone in raw["zones"]:
        if zone["id"] in membership:
            zone["storeIds"] = membership[zone["id"]]
    return GameStateSnapshot.from_json(raw)


def test_zone_store_lists_make_the_whole_map_known_from_the_first_snapshot() -> None:
    st = fresh()
    st.apply_state(listed_state())
    obs = st.observation()
    assert len(obs.stores) == 24 and all(s.zone_ids for s in obs.stores.values())
    assert all(z.complete and z.store_ids for z in obs.zones.values())
    first, last_zone = min(obs.stores), max(obs.zones)
    assert obs.stores[first].zone_ids == (min(obs.zones), last_zone)  # a store may serve several zones
    assert first in obs.zones[last_zone].store_ids
    # Every store is in the lists of exactly the zones it says it serves.
    for store in obs.stores.values():
        assert {z.id for z in obs.zones.values() if store.id in z.store_ids} == set(store.zone_ids or ())
    # What the auction then announces about a store agrees with it and changes nothing.
    before = st.observation().stores
    st.apply_state(listed_state(phase="AUCTION"))
    assert st.observation().stores == before


def test_zone_store_lists_are_used_only_when_complete_and_consistent() -> None:
    # One zone without its list: a store could also serve that zone, so nothing is concluded.
    complete = listed_state()
    some = {z.id: list(z.store_ids or ()) for z in complete.zones[1:]}
    st = fresh()
    st.apply_state(listed_state(some))
    obs = st.observation()
    assert all(s.zone_ids is None for s in obs.stores.values())
    assert not any(z.complete for z in obs.zones.values())
    # A list naming a store the same response does not describe is not one to rely on.
    wrong = {z.id: list(z.store_ids or ()) for z in complete.zones}
    wrong[complete.zones[0].id].append(10_000)
    st = fresh()
    st.apply_state(listed_state(wrong))
    assert all(s.zone_ids is None for s in st.observation().stores.values())


def test_a_store_that_no_zone_lists_stays_unknown() -> None:
    complete = listed_state()
    orphan = complete.zones[1].store_ids[0]  # type: ignore[index]
    without = {z.id: [i for i in (z.store_ids or ()) if i != orphan] for z in complete.zones}
    st = fresh()
    st.apply_state(listed_state(without))
    obs = st.observation()
    assert obs.stores[orphan].zone_ids is None  # not "a store without customers"
    assert all(s.zone_ids for sid, s in obs.stores.items() if sid != orphan)
    assert all(z.complete for z in obs.zones.values())


def test_recorded_state_with_zone_store_lists_agrees_with_what_the_auction_says(
    sse_events: dict[str, Any],
) -> None:
    """The whole Default map is known from one recorded lobby state, and it says about a store what
    the auction event recorded earlier from the same map says."""
    st = fresh()
    st.apply_state(GameStateSnapshot.from_json(fixture_json("game_state_zone_stores.json")))
    obs = st.observation()
    assert len(obs.stores) == 24 and all(s.zone_ids for s in obs.stores.values())
    assert all(z.complete for z in obs.zones.values())
    assert sum(len(s.zone_ids or ()) == 2 for s in obs.stores.values()) == 5
    known = dict(obs.stores)
    rnd = st.apply_auction(AuctionEvent.from_json(sse_events["auction_open"]))
    assert rnd is not None
    assert (
        st.observation().stores[rnd.store_id].zone_ids
        == known[rnd.store_id].zone_ids
        == (st.zone_id("Sandsong Ridge"),)
    )


def test_geometry_gives_membership_before_the_auction(sse_events: dict[str, Any]) -> None:
    st = fresh()
    raw = fixture_json("game_state.json")
    raw.update(
        phase="LOBBY",
        gameName="g",
        stores=[
            {"id": 1, "name": "Goldsand Trading Post 2", "rating": 3.0, "owner": None},
            {"id": 2, "name": "Addax Dry Goods 2", "rating": 3.0, "owner": None},
        ],
        zones=[
            {"id": 10, "name": "Drywell Refuge 2", "population": 290},
            {"id": 11, "name": "Hoopoe Ridge 2", "population": 290},
            {"id": 12, "name": "Aloe Refuge 2", "population": 220},
        ],
    )
    st.apply_state(GameStateSnapshot.from_json(raw))
    st.apply_map(MapData.from_json(fixture_json("game_map_no_geometry.json")))
    assert st.observation().stores[1].zone_ids is None
    st.apply_map(MapData.from_json(sse_events["game_map_with_geometry"]))
    obs = st.observation()
    assert (
        obs.stores[1].zone_ids == (10,)
        and obs.stores[2].zone_ids == (11, 12)
        and obs.stores[2].capacity == 310
    )
    assert all(z.complete for z in obs.zones.values())


def test_store_detail_fills_capacity_and_own_data() -> None:
    st = fresh()
    st.apply_state(lobby_state())
    st.apply_suppliers(tuple(SupplierInfo.from_json(x) for x in fixture_json("suppliers.json")))
    st.apply_store_detail(StoreDetail.from_json(fixture_json("store_own.json")))
    obs = st.observation()
    assert obs.own[9].capacity == 400 and obs.own[9].stock == 72 and obs.own[9].price == 40


def test_duration_limit_gives_a_lower_bound_unless_length_was_announced() -> None:
    st = fresh()
    st.note_duration_limit(5)
    assert (st.max_contract_duration, st.playing_ticks, st.playing_ticks_exact) == (5, 50, False)
    announced = fresh(SPICEBOT_OVERRIDES__PLAYING_TICKS="1800")
    assert (announced.max_contract_duration, announced.playing_ticks, announced.playing_ticks_exact) == (
        180,
        1800,
        True,
    )
    announced.note_duration_limit(180)
    assert announced.playing_ticks == 1800 and announced.playing_ticks_exact


def test_new_lobby_after_a_game_resets_everything_tied_to_that_game(sse_events: dict[str, Any]) -> None:
    st = fresh()
    st.apply_state(lobby_state())
    st.apply_tick(TickEvent.from_json(sse_events["tick"]))
    st.apply_market(MarketEvent.from_json(sse_events["market"]))
    st.note_duration_limit(4)
    finished = dict(sse_events["tick"], phase="FINISHED", tick=40)
    st.apply_tick(TickEvent.from_json(finished))
    generation = st.generation
    # After FINISHED the server reports default settings and no game name: they must not be trusted (E6).
    st.apply_state(
        GameStateSnapshot.from_json(dict(fixture_json("game_state.json"), phase="FINISHED", gameName=None))
    )
    assert st.generation == generation and st.game_name == "g1"
    assert st.apply_state(lobby_state(gameName="g2")) is True
    assert st.generation == generation + 1 and st.phase == "LOBBY" and st.tick == 0
    assert st.stock == {} and st.contracts == {} and st.max_contract_duration is None and st.game_name == "g2"
    assert st.me == "Team Alpha"  # identity survives


def test_lobby_tick_snapshot_also_triggers_the_reset(sse_events: dict[str, Any]) -> None:
    st = fresh()
    st.apply_state(lobby_state())
    st.apply_tick(TickEvent.from_json(dict(sse_events["tick"], phase="FINISHED", tick=40)))
    st.apply_tick(TickEvent.from_json({"tick": 0, "phase": "LOBBY", "leaderboard": []}))
    assert st.generation == 1 and st.stores == {} and st.phase == "LOBBY"


def _played_out(sse_events: dict[str, Any]) -> GameState:
    st = fresh()
    st.apply_state(lobby_state())
    st.apply_tick(TickEvent.from_json(sse_events["tick"]))
    st.apply_market(MarketEvent.from_json(sse_events["market"]))
    st.apply_tick(TickEvent.from_json(dict(sse_events["tick"], phase="FINISHED", tick=40)))
    return st


def test_an_auction_after_a_played_game_is_a_new_game_even_if_its_lobby_was_never_seen(
    sse_events: dict[str, Any],
) -> None:
    """The server sends no event when a game is published and a lobby can be shorter than the poll
    of the state; the practice server also gives every game the same name and map. The bot then
    kept the finished game's state and tick counter and decided nothing in the next game."""
    st = _played_out(sse_events)
    auction = lobby_state(phase="AUCTION")  # same name, same map, nothing owned yet
    # An answer that a background task asked for may be an old one: nothing is concluded from it ...
    assert st.apply_state(auction) is False and st.generation == 0 and st.tick == 40
    # ... and it does not hide the new game from the next poll of the main loop.
    assert st.apply_state(auction, in_order=True) is True
    assert st.generation == 1 and st.phase == "AUCTION" and st.tick == 0
    assert st.stock == {} and st.contracts == {} and not st.played_out
    assert st.apply_state(auction, in_order=True) is False, "the new game is not new twice"


def test_a_tick_of_another_game_after_the_end_is_a_new_game(sse_events: dict[str, Any]) -> None:
    st = _played_out(sse_events)
    st.apply_tick(TickEvent.from_json(dict(sse_events["tick"], tick=3)))  # lobby and auction both missed
    assert st.generation == 1 and st.phase == "PLAYING" and st.tick == 3 and st.stock == {}


def test_a_game_cancelled_before_its_first_tick_proves_nothing_about_the_next() -> None:
    """After a cancelled auction an AUCTION answer can be an old one of the same game."""
    st = fresh()
    st.apply_state(lobby_state())
    st.apply_state(lobby_state(phase="AUCTION"))
    st.apply_state(lobby_state(phase="FINISHED"))
    assert st.apply_state(lobby_state(phase="AUCTION"), in_order=True) is False and st.generation == 0


def test_standings_read_during_the_auction_reach_the_observation() -> None:
    """No tick carries the standings before PLAYING; the bot reads them before each decisive bid,
    because they say how much cash every rival has left."""
    st = fresh()
    st.apply_leaderboard(())  # an empty answer changes nothing
    assert st.standings == () and st.team_count == 0
    board = [LeaderboardEntry.from_json(e) for e in fixture_json("leaderboard.json")]
    st.apply_leaderboard(board)
    assert [s.team for s in st.standings] == [e.team_name for e in board]
    assert [s.balance for s in st.standings] == [e.balance for e in board]
    assert st.team_count == len(board)


def test_observation_needs_identity() -> None:
    s = make_settings()
    with pytest.raises(RuntimeError, match="identity"):
        GameState(s.overrides, s.priors).observation()


def test_several_products_are_reported_and_the_largest_is_used(caplog: pytest.LogCaptureFixture) -> None:
    st = fresh()
    raw = fixture_json("suppliers.json")
    raw[0] = dict(raw[0], productCategory="OTHER", qualityTier="STANDARD")
    st.apply_suppliers(tuple(SupplierInfo.from_json(x) for x in raw))
    assert st.multiple_products and st.sku == ("PRODUCE", "STANDARD") and len(st.suppliers) == 6
