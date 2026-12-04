"""Parsing of real payloads captured from the server (tests/fixtures)."""

from __future__ import annotations

from typing import Any

import pytest

from conftest import fixture_json
from spicebot.api.errors import SchemaError
from spicebot.api.models import (
    AuctionEvent,
    ContractsEvent,
    GameStateSnapshot,
    LeaderboardEntry,
    MapData,
    MarketEvent,
    StoreDetail,
    SupplierInfo,
    TeamInfo,
    TickEvent,
    ZoneStatsEvent,
)

SKU = ("PRODUCE", "STANDARD")


def test_team_info() -> None:
    me = TeamInfo.from_json(fixture_json("teams_me.json"))
    assert me.team_name == "Team Alpha" and isinstance(me.balance, int)


def test_game_state() -> None:
    s = GameStateSnapshot.from_json(fixture_json("game_state.json"))
    assert s.phase == "FINISHED" and len(s.stores) == 24 and len(s.zones) == 8
    assert sum(z.population for z in s.zones) == 2680
    assert s.auction is not None and s.auction.max_stores_per_team == 2 and s.auction.bid_cooldown_ms == 500
    assert s.lobby_teams is None  # only present in LOBBY
    assert all(st.prices is None or isinstance(st.prices, dict) for st in s.stores)
    assert {st.owner for st in s.stores} >= {None}


def test_game_state_in_lobby_and_without_auction_settings() -> None:
    raw = fixture_json("game_state.json")
    raw["phase"] = "LOBBY"
    raw["lobbyTeams"] = [
        {"name": "Team Alpha", "displayName": "A", "connected": True},
        {"name": "Team Beta", "connected": False},
    ]
    raw["someFutureField"] = {"x": 1}
    s = GameStateSnapshot.from_json(raw)
    assert s.lobby_teams is not None and [t.connected for t in s.lobby_teams] == [True, False]
    del raw["auctionSettings"]
    assert GameStateSnapshot.from_json(raw).auction is None  # reported as unknown, never invented


def test_store_detail_visibility() -> None:
    own = StoreDetail.from_json(fixture_json("store_own.json"))
    assert own.shelf_capacity == 400 and own.inventory == {SKU: 72} and own.prices == {SKU: 40}
    rival = StoreDetail.from_json(fixture_json("store_rival.json"))
    assert rival.inventory is None and rival.prices is None and rival.owner == "Team Alpha"


def test_suppliers() -> None:
    sups = [SupplierInfo.from_json(x) for x in fixture_json("suppliers.json")]
    assert len(sups) == 7 and {s.sku for s in sups} == {SKU}
    assert min(s.price_per_unit for s in sups) == 18 and sum(s.capacity_per_tick for s in sups) == 5027
    assert all(s.queued_quantity is None and s.active_teams is None for s in sups)
    assert sups[0].free_capacity == sups[0].capacity_per_tick - sups[0].used_capacity


def test_leaderboard_with_and_without_classification(sse_events: dict[str, Any]) -> None:
    rows = [LeaderboardEntry.from_json(x) for x in fixture_json("leaderboard.json")]
    assert all(r.classification is None for r in rows)
    tick = TickEvent.from_json(sse_events["tick"])
    assert tick.tick == 1 and tick.phase == "PLAYING"
    assert [e.classification for e in tick.leaderboard] == [None, "DNQ"]


def test_map_data(sse_events: dict[str, Any]) -> None:
    assert MapData.from_json(fixture_json("game_map_no_geometry.json")).store_zones is None
    m = MapData.from_json(sse_events["game_map_with_geometry"])
    assert m.map_id == 2 and m.store_zones == {
        "Goldsand Trading Post 2": ("Drywell Refuge 2",),
        "Addax Dry Goods 2": ("Hoopoe Ridge 2", "Aloe Refuge 2"),
    }
    assert m.store_capacities["Addax Dry Goods 2"] == 310
    broken = {"mapId": 2, "data": {"stores": [{"name": "X", "shelfCapacity": 1}]}}  # geometry without zones
    assert MapData.from_json(broken).store_zones is None


def test_stream_events(sse_events: dict[str, Any]) -> None:
    opened = AuctionEvent.from_json(sse_events["auction_open"])
    assert (opened.round_id, opened.status, opened.current_leader, opened.current_high_bid) == (
        1,
        "OPEN",
        None,
        0,
    )
    assert opened.zone_names == ("Sandsong Ridge",) and opened.shelf_capacity == 440 and not opened.restricted
    closed = AuctionEvent.from_json(sse_events["auction_closed"])
    assert closed.win_outcome == "FALLBACK" and closed.current_leader == "Team Gamma"

    market = MarketEvent.from_json(sse_events["market"])
    assert [s.used_shelf_space for s in market.stores] == [0, 72]
    assert (
        market.stores[0].inventory == {}
        and market.stores[1].inventory == {SKU: 72}
        and market.stores[1].free_space == 328
    )

    contracts = ContractsEvent.from_json(sse_events["contracts"])
    assert [c.status for c in contracts.contracts] == ["ACTIVE", "QUEUED"]
    assert contracts.contracts[1].start_tick is None and contracts.contracts[0].cost_per_tick == 950
    assert contracts.expired == (5,) and contracts.cancelled == ()
    assert ContractsEvent.from_json(sse_events["contracts_empty"]).contracts == ()

    zones = ZoneStatsEvent.from_json(sse_events["zone_stats"])
    assert zones.zones[0].population == 400 and [s.owner for s in zones.zones[0].stores] == [
        "Team Alpha",
        None,
    ]


@pytest.mark.parametrize(
    ("cls", "payload"),
    [
        (TeamInfo, {"teamName": "A"}),  # balance missing
        (TeamInfo, {"teamName": "A", "balance": "100"}),  # balance as a string
        (TeamInfo, {"teamName": "A", "balance": True}),  # bool is not a number
        (TeamInfo, ["not", "an", "object"]),
        (StoreDetail, {"id": 1, "name": "S", "rating": 3.0}),  # shelfCapacity missing
        (
            SupplierInfo,
            {
                "id": 1,
                "name": "S",
                "productCategory": "P",
                "qualityTier": "Q",
                "pricePerUnit": 18.5,
                "capacityPerTick": 10,
                "usedCapacity": 0,
            },
        ),  # fractional price
        (AuctionEvent, {"roundId": 1, "storeName": "S", "status": "OPEN"}),  # deadline missing
        (GameStateSnapshot, {"phase": "LOBBY", "tick": 0, "stores": [], "zones": "nope"}),
        (MarketEvent, {"stores": [{"storeId": 1}]}),
        (TickEvent, {"phase": "PLAYING"}),
    ],
)
def test_critical_fields_are_strict(cls: Any, payload: Any) -> None:
    with pytest.raises(SchemaError):
        cls.from_json(payload)


def test_integral_floats_are_accepted_as_integers() -> None:
    assert TeamInfo.from_json({"teamName": "A", "balance": 100000.0}).balance == 100000
