"""Typed views of the server's JSON payloads.

Parsing is tolerant where it is safe and strict where it matters:
  * unknown fields are ignored, so compatible server changes do not break the bot;
  * optional fields fall back to "unknown" (``None`` / empty), never to an invented value;
  * a missing or mistyped *critical* field raises :class:`SchemaError`, and the caller must then
    act conservatively instead of guessing.

Shapes were captured from the real server in experiments E1-E3 (see docs/API_ANALYSIS.md).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from spicebot.api.errors import SchemaError

#: A product is identified by (productCategory, qualityTier).
Sku = tuple[str, str]


# --------------------------------------------------------------------------- field helpers


def _obj(value: Any, what: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise SchemaError(what, f"expected an object, got {type(value).__name__}")
    return value


def _list(d: Mapping[str, Any], key: str, what: str) -> list[Any]:
    value = d.get(key)
    if not isinstance(value, list):
        raise SchemaError(what, f"field {key!r} must be an array")
    return value


def _opt_list(d: Mapping[str, Any], key: str) -> list[Any]:
    value = d.get(key)
    return value if isinstance(value, list) else []


def _as_int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return None


def _int(d: Mapping[str, Any], key: str, what: str) -> int:
    value = _as_int(d.get(key))
    if value is None:
        raise SchemaError(what, f"field {key!r} must be an integer, got {d.get(key)!r}")
    return value


def _opt_int(d: Mapping[str, Any], key: str) -> int | None:
    return _as_int(d.get(key))


def _num(d: Mapping[str, Any], key: str, what: str) -> float:
    value = d.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
        raise SchemaError(what, f"field {key!r} must be a number, got {value!r}")
    return float(value)


def _str(d: Mapping[str, Any], key: str, what: str) -> str:
    value = d.get(key)
    if not isinstance(value, str) or not value:
        raise SchemaError(what, f"field {key!r} must be a non-empty string, got {value!r}")
    return value


def _opt_str(d: Mapping[str, Any], key: str) -> str | None:
    value = d.get(key)
    return value if isinstance(value, str) and value else None


def _sku_map(items: Any, value_key: str, what: str) -> dict[Sku, int] | None:
    """Parse ``[{productCategory, qualityTier, <value_key>}]``; ``None`` means "not visible"."""
    if items is None:
        return None
    if not isinstance(items, list):
        raise SchemaError(what, "expected an array of per-product entries")
    out: dict[Sku, int] = {}
    for item in items:
        d = _obj(item, what)
        out[(_str(d, "productCategory", what), _str(d, "qualityTier", what))] = _int(d, value_key, what)
    return out


# --------------------------------------------------------------------------- REST payloads


@dataclass(frozen=True, slots=True)
class TeamInfo:
    team_name: str
    display_name: str | None
    balance: int

    @classmethod
    def from_json(cls, data: Any) -> TeamInfo:
        d = _obj(data, "teams/me")
        return cls(
            _str(d, "teamName", "teams/me"), _opt_str(d, "displayName"), _int(d, "balance", "teams/me")
        )


@dataclass(frozen=True, slots=True)
class AuctionSettings:
    starting_balance: int
    round_duration_s: int
    poll_interval_ms: int
    bid_cooldown_ms: int
    max_stores_per_team: int
    min_bid: int
    max_bid: int

    @classmethod
    def from_json(cls, data: Any) -> AuctionSettings:
        w = "auctionSettings"
        d = _obj(data, w)
        return cls(
            starting_balance=_int(d, "startingBalance", w),
            round_duration_s=_int(d, "roundDurationSeconds", w),
            poll_interval_ms=_int(d, "pollIntervalMs", w),
            bid_cooldown_ms=_int(d, "bidCooldownMs", w),
            max_stores_per_team=_int(d, "maxStoresPerTeam", w),
            min_bid=_int(d, "minBid", w),
            max_bid=_int(d, "maxBid", w),
        )


@dataclass(frozen=True, slots=True)
class StoreSummary:
    id: int
    name: str
    rating: float
    owner: str | None
    #: Selling prices by product; ``None`` when the viewer may not see them.
    prices: dict[Sku, int] | None

    @classmethod
    def from_json(cls, data: Any) -> StoreSummary:
        w = "game/state.stores[]"
        d = _obj(data, w)
        return cls(
            _int(d, "id", w),
            _str(d, "name", w),
            _num(d, "rating", w),
            _opt_str(d, "owner"),
            _sku_map(d.get("pricing"), "price", w),
        )


@dataclass(frozen=True, slots=True)
class ZoneSummary:
    id: int
    name: str
    population: int
    #: Ids of the stores serving the zone, as in ``stores[].id`` of the same response. ``None`` on a
    #: server that does not publish them (the organizers added the field on 2026-12-04) or if it
    #: is not a list of integers; membership is then learned as before, from the map geometry,
    #: the auction events and the zone statistics.
    store_ids: tuple[int, ...] | None = None

    @classmethod
    def from_json(cls, data: Any) -> ZoneSummary:
        w = "game/state.zones[]"
        d = _obj(data, w)
        store_ids = None
        raw = d.get("storeIds")
        if isinstance(raw, list):
            ids = [_as_int(x) for x in raw]
            if all(i is not None for i in ids):
                store_ids = tuple(i for i in ids if i is not None)
        return cls(_int(d, "id", w), _str(d, "name", w), _int(d, "population", w), store_ids)


@dataclass(frozen=True, slots=True)
class LobbyTeam:
    name: str
    display_name: str | None
    connected: bool


@dataclass(frozen=True, slots=True)
class GameStateSnapshot:
    phase: str
    tick: int
    game_name: str | None
    map_id: int | None
    #: ``None`` only if the server omitted it; callers must then refuse to bid.
    auction: AuctionSettings | None
    stores: tuple[StoreSummary, ...]
    zones: tuple[ZoneSummary, ...]
    #: Present only during LOBBY.
    lobby_teams: tuple[LobbyTeam, ...] | None
    team_display_names: Mapping[str, str]
    supplier_associations_visible: bool
    store_revenue_visible: bool

    @classmethod
    def from_json(cls, data: Any) -> GameStateSnapshot:
        w = "game/state"
        d = _obj(data, w)
        lobby = None
        if isinstance(d.get("lobbyTeams"), list):
            lobby = tuple(
                LobbyTeam(_str(t, "name", w), _opt_str(t, "displayName"), bool(t.get("connected")))
                for t in (_obj(x, w) for x in d["lobbyTeams"])
            )
        names = d.get("teamDisplayNames")
        return cls(
            phase=_str(d, "phase", w),
            tick=_int(d, "tick", w),
            game_name=_opt_str(d, "gameName"),
            map_id=_opt_int(d, "mapId"),
            auction=AuctionSettings.from_json(d["auctionSettings"])
            if d.get("auctionSettings") is not None
            else None,
            stores=tuple(StoreSummary.from_json(s) for s in _list(d, "stores", w)),
            zones=tuple(ZoneSummary.from_json(z) for z in _list(d, "zones", w)),
            lobby_teams=lobby,
            team_display_names=dict(names) if isinstance(names, Mapping) else {},
            supplier_associations_visible=bool(d.get("supplierAssociationsVisible")),
            store_revenue_visible=bool(d.get("storeRevenueVisible")),
        )


@dataclass(frozen=True, slots=True)
class StoreDetail:
    id: int
    name: str
    rating: float
    shelf_capacity: int
    owner: str | None
    #: Units on the shelf by product; ``None`` when the viewer may not see them.
    inventory: dict[Sku, int] | None
    prices: dict[Sku, int] | None

    @classmethod
    def from_json(cls, data: Any) -> StoreDetail:
        w = "stores/{id}"
        d = _obj(data, w)
        return cls(
            id=_int(d, "id", w),
            name=_str(d, "name", w),
            rating=_num(d, "rating", w),
            shelf_capacity=_int(d, "shelfCapacity", w),
            owner=_opt_str(d, "owner"),
            inventory=_sku_map(d.get("inventory"), "quantity", w),
            prices=_sku_map(d.get("pricing"), "price", w),
        )


@dataclass(frozen=True, slots=True)
class SupplierInfo:
    id: int
    name: str
    sku: Sku
    price_per_unit: int
    capacity_per_tick: int
    used_capacity: int
    #: Sum of queued quantity; only when the organizers enable ``exposeQueuedDemand``.
    queued_quantity: int | None
    #: Teams with active contracts; only when supplier associations are visible.
    active_teams: tuple[str, ...] | None

    @property
    def free_capacity(self) -> int:
        return max(0, self.capacity_per_tick - self.used_capacity)

    @classmethod
    def from_json(cls, data: Any) -> SupplierInfo:
        w = "suppliers[]"
        d = _obj(data, w)
        teams = d.get("activeTeams")
        return cls(
            id=_int(d, "id", w),
            name=_str(d, "name", w),
            sku=(_str(d, "productCategory", w), _str(d, "qualityTier", w)),
            price_per_unit=_int(d, "pricePerUnit", w),
            capacity_per_tick=_int(d, "capacityPerTick", w),
            used_capacity=_int(d, "usedCapacity", w),
            queued_quantity=_opt_int(d, "queuedQuantity"),
            active_teams=tuple(str(t) for t in teams) if isinstance(teams, list) else None,
        )


@dataclass(frozen=True, slots=True)
class LeaderboardEntry:
    team_name: str
    score: int
    balance: int
    total_revenue: int
    classification: str | None
    dsq_reason: str | None

    @classmethod
    def from_json(cls, data: Any) -> LeaderboardEntry:
        w = "leaderboard[]"
        d = _obj(data, w)
        return cls(
            team_name=_str(d, "teamName", w),
            score=_int(d, "score", w),
            balance=_int(d, "balance", w),
            total_revenue=_int(d, "totalRevenue", w),
            classification=_opt_str(d, "classificationStatus"),
            dsq_reason=_opt_str(d, "dsqReason"),
        )


@dataclass(frozen=True, slots=True)
class MapData:
    map_id: int | None
    #: Store name -> zone names. ``None`` when the selected map carries no geometry
    #: (``data: null``); membership must then be learned from auction and zone-stats events.
    store_zones: Mapping[str, tuple[str, ...]] | None
    store_capacities: Mapping[str, int]

    @classmethod
    def from_json(cls, data: Any) -> MapData:
        d = _obj(data, "game/map")
        geo = d.get("data")
        store_zones: dict[str, tuple[str, ...]] | None = None
        capacities: dict[str, int] = {}
        if isinstance(geo, Mapping) and isinstance(geo.get("stores"), list):
            store_zones = {}
            for item in geo["stores"]:
                if not isinstance(item, Mapping) or not isinstance(item.get("name"), str):
                    continue
                zones = item.get("zones")
                if not isinstance(zones, list) or not all(isinstance(z, str) for z in zones):
                    # Geometry without membership is useless for valuation: report "unknown".
                    store_zones = None
                    break
                store_zones[item["name"]] = tuple(zones)
                cap = _as_int(item.get("shelfCapacity"))
                if cap is not None:
                    capacities[item["name"]] = cap
        return cls(map_id=_opt_int(d, "mapId"), store_zones=store_zones or None, store_capacities=capacities)


# --------------------------------------------------------------------------- SSE payloads


@dataclass(frozen=True, slots=True)
class TickEvent:
    tick: int
    phase: str
    leaderboard: tuple[LeaderboardEntry, ...]

    @classmethod
    def from_json(cls, data: Any) -> TickEvent:
        w = "event tick"
        d = _obj(data, w)
        return cls(
            _int(d, "tick", w),
            _str(d, "phase", w),
            tuple(LeaderboardEntry.from_json(e) for e in _opt_list(d, "leaderboard")),
        )


@dataclass(frozen=True, slots=True)
class MarketStore:
    store_id: int
    store_name: str
    rating: float
    shelf_capacity: int
    used_shelf_space: int
    inventory: dict[Sku, int]

    @property
    def free_space(self) -> int:
        return max(0, self.shelf_capacity - self.used_shelf_space)


@dataclass(frozen=True, slots=True)
class MarketEvent:
    stores: tuple[MarketStore, ...]

    @classmethod
    def from_json(cls, data: Any) -> MarketEvent:
        w = "event market"
        stores = []
        for item in _list(_obj(data, w), "stores", w):
            d = _obj(item, w)
            stores.append(
                MarketStore(
                    store_id=_int(d, "storeId", w),
                    store_name=_str(d, "storeName", w),
                    rating=_num(d, "rating", w),
                    shelf_capacity=_int(d, "shelfCapacity", w),
                    used_shelf_space=_int(d, "usedShelfSpace", w),
                    inventory=_sku_map(d.get("inventory") or [], "quantity", w) or {},
                )
            )
        return cls(tuple(stores))


@dataclass(frozen=True, slots=True)
class ContractState:
    contract_id: int
    supplier_id: int
    supplier_name: str | None
    store_id: int
    quantity_per_tick: int
    offered_price: int
    duration_ticks: int
    start_tick: int | None
    end_tick: int
    status: str

    @property
    def cost_per_tick(self) -> int:
        return self.offered_price * self.quantity_per_tick

    @classmethod
    def from_json(cls, data: Any) -> ContractState:
        w = "event contracts[]"
        d = _obj(data, w)
        return cls(
            contract_id=_int(d, "contractId", w),
            supplier_id=_int(d, "supplierId", w),
            supplier_name=_opt_str(d, "supplierName"),
            store_id=_int(d, "storeId", w),
            quantity_per_tick=_int(d, "quantityPerTick", w),
            offered_price=_int(d, "offeredPrice", w),
            duration_ticks=_int(d, "durationTicks", w),
            start_tick=_opt_int(d, "startTick"),
            end_tick=_int(d, "endTick", w),
            status=_str(d, "status", w),
        )


@dataclass(frozen=True, slots=True)
class ContractsEvent:
    contracts: tuple[ContractState, ...]
    #: Terminal ids are sent once per connection and replayed in full after a reconnect.
    expired: tuple[int, ...]
    cancelled: tuple[int, ...]

    @classmethod
    def from_json(cls, data: Any) -> ContractsEvent:
        w = "event contracts"
        d = _obj(data, w)

        def ids(key: str) -> tuple[int, ...]:
            return tuple(i for i in (_as_int(v) for v in _opt_list(d, key)) if i is not None)

        return cls(
            tuple(ContractState.from_json(c) for c in _list(d, "contracts", w)),
            ids("expired"),
            ids("cancelled"),
        )


@dataclass(frozen=True, slots=True)
class AuctionEvent:
    round_id: int
    store_name: str
    shelf_capacity: int | None
    current_high_bid: int
    current_leader: str | None
    ends_at_epoch_ms: int
    status: str
    zone_names: tuple[str, ...]
    win_outcome: str | None
    #: Always false in the server version we analysed; kept so a change is noticed, not ignored.
    restricted: bool

    @classmethod
    def from_json(cls, data: Any) -> AuctionEvent:
        w = "event auction"
        d = _obj(data, w)
        return cls(
            round_id=_int(d, "roundId", w),
            store_name=_str(d, "storeName", w),
            shelf_capacity=_opt_int(d, "shelfCapacity"),
            current_high_bid=_opt_int(d, "currentHighBid") or 0,
            current_leader=_opt_str(d, "currentLeader"),
            ends_at_epoch_ms=_int(d, "endsAtEpochMs", w),
            status=_str(d, "status", w),
            zone_names=tuple(z for z in _opt_list(d, "zoneNames") if isinstance(z, str)),
            win_outcome=_opt_str(d, "winOutcome"),
            restricted=bool(d.get("restricted")),
        )


@dataclass(frozen=True, slots=True)
class StoreStat:
    store_id: int
    store_name: str
    rating: float
    owner: str | None


@dataclass(frozen=True, slots=True)
class ZoneStat:
    zone_id: int
    zone_name: str
    population: int
    stores: tuple[StoreStat, ...]


@dataclass(frozen=True, slots=True)
class ZoneStatsEvent:
    zones: tuple[ZoneStat, ...]

    @classmethod
    def from_json(cls, data: Any) -> ZoneStatsEvent:
        w = "event zone-stats"
        zones = []
        for item in _list(_obj(data, w), "zones", w):
            z = _obj(item, w)
            stores = tuple(
                StoreStat(
                    _int(s, "storeId", w),
                    _str(s, "storeName", w),
                    _num(s, "rating", w),
                    _opt_str(s, "ownerTeam"),
                )
                for s in (_obj(x, w) for x in _list(z, "stores", w))
            )
            zones.append(
                ZoneStat(_int(z, "zoneId", w), _str(z, "zoneName", w), _int(z, "population", w), stores)
            )
        return cls(tuple(zones))
