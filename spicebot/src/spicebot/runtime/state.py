"""Local mirror of the game, rebuilt from what the server tells us.

The server is always right: every ``apply_*`` method overwrites the corresponding part of the
mirror with fresh server data, and nothing here is used to *decide* what the server state is.
The mirror exists so that an :class:`~spicebot.core.model.Observation` can be assembled at any
moment from the pieces that arrive separately (REST snapshots and stream events).
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass, field

from spicebot.api import contract as c
from spicebot.api.models import (
    AuctionEvent,
    ContractsEvent,
    GameStateSnapshot,
    LeaderboardEntry,
    MapData,
    MarketEvent,
    Sku,
    StoreDetail,
    TickEvent,
    ZoneStatsEvent,
    ZoneSummary,
)
from spicebot.api.models import SupplierInfo as ApiSupplier
from spicebot.config import GameParamValues
from spicebot.core.model import (
    AuctionRules,
    ContractInfo,
    Observation,
    OwnStore,
    RoundInfo,
    Standing,
    StoreInfo,
    SupplierInfo,
    ZoneInfo,
)
from spicebot.logging_setup import event
from spicebot.rules.formulas import GameParams, max_contract_duration, playing_ticks_range

log = logging.getLogger("spicebot.state")


class IncompleteBeliefs(Exception):
    """A rule parameter has neither an announced value nor a prior. Acting would mean guessing."""


def beliefs_from(overrides: GameParamValues, priors: GameParamValues) -> GameParams:
    """Rule parameters to plan with: announced values win over priors. Nothing is invented."""

    def pick(name: str) -> float:
        value = getattr(overrides, name)
        if value is None:
            value = getattr(priors, name)
        if value is None:
            raise IncompleteBeliefs(
                f"no announced value and no prior for {name!r}; set it in [overrides] or [priors]"
            )
        return value

    return GameParams(
        demand_per_customer=pick("demand_per_customer"),
        demand_elasticity_k=pick("demand_elasticity_k"),
        fulfillment_target=pick("fulfillment_target"),
        fulfillment_reward_scale=pick("fulfillment_reward_scale"),
        stockout_penalty_scale=pick("stockout_penalty_scale"),
        rating_delta_scale=pick("rating_delta_scale"),
        initial_rating=pick("initial_rating"),
        min_rating=pick("min_rating"),
        max_rating=pick("max_rating"),
        contract_cancel_penalty_percent=int(pick("contract_cancel_penalty_percent")),
        max_contract_duration_fraction=pick("max_contract_duration_fraction"),
    )


@dataclass(slots=True)
class _Store:
    id: int
    name: str
    rating: float
    owner: str | None = None
    capacity: int | None = None
    zone_ids: set[int] | None = None


@dataclass(slots=True)
class _Zone:
    id: int
    name: str
    population: int
    store_ids: set[int] = field(default_factory=set)
    complete: bool = False


class GameState:
    def __init__(self, overrides: GameParamValues, priors: GameParamValues) -> None:
        self._overrides = overrides
        self.params = beliefs_from(overrides, priors)
        self.me: str | None = None
        self.balance = 0
        #: Incremented whenever a new game is detected, so the runtime can rediscover the world.
        self.generation = 0
        self.reset_game()

    # ------------------------------------------------------------------ lifecycle

    def reset_game(self) -> None:
        """Forget everything tied to one game. Identity, configuration and beliefs are kept."""
        self.phase = c.PHASE_LOBBY
        self.tick = 0
        self.game_name: str | None = None
        self.map_id: int | None = None
        self.auction: AuctionRules | None = None
        self.stores: dict[int, _Store] = {}
        self.zones: dict[int, _Zone] = {}
        self.suppliers: dict[int, SupplierInfo] = {}
        self.sku: Sku | None = None
        self.multiple_products = False
        self.stock: dict[int, int] = {}
        self.prices: dict[int, int] = {}
        self.contracts: dict[int, ContractInfo] = {}
        self.standings: tuple[Standing, ...] = ()
        self.team_count = 0
        self.open_rounds: dict[int, RoundInfo] = {}
        self.closed_rounds: dict[int, AuctionEvent] = {}
        #: Rounds that closed while our stream was down (no CLOSED frame reached us), by id; the
        #: round as last seen, or ``None`` for an id never seen. Their closing price is unknown.
        self.missed_rounds: dict[int, RoundInfo | None] = {}
        #: Rounds before the first one this process saw, when it reconnected after the auction
        #: had begun (an estimate made by the runtime; 0 when the auction was seen from its start).
        self.rounds_missed_before = 0
        self._rounds_closed_floor = 0
        #: Two rounds were open at once in this game (ZONE_PARALLEL).
        self.parallel_rounds_seen = False
        self.auctioned_store_ids: set[int] = set()
        self.max_contract_duration: int | None = None
        self.playing_ticks: int | None = self._overrides.playing_ticks
        self.playing_ticks_exact = self._overrides.playing_ticks is not None
        if self.playing_ticks is not None:
            self.max_contract_duration = max_contract_duration(
                self.playing_ticks, self.params.max_contract_duration_fraction
            )
        self.restricted_rounds_seen = False
        #: This game was seen FINISHED after at least one tick: whatever the server runs next is another game.
        self.played_out = False

    # ------------------------------------------------------------------ lookups

    def store_id(self, name: str) -> int | None:
        return next((s.id for s in self.stores.values() if s.name == name), None)

    def zone_id(self, name: str) -> int | None:
        return next((z.id for z in self.zones.values() if z.name == name), None)

    def my_store_ids(self) -> list[int]:
        return sorted(s.id for s in self.stores.values() if self.me is not None and s.owner == self.me)

    @property
    def stores_total(self) -> int:
        return len(self.stores)

    def rounds_closed(self) -> int:
        """Auction rounds of this game that have closed, including those whose CLOSED frame never
        reached us. Counting only the frames received, a bot that lost its stream for six rounds
        (game 13) believed six more rounds were to come until the end of the auction, and its
        "last rounds" rules for a first store would fire six rounds late.

        The server creates every round of a game at once (consecutive ids) and opens them in id
        order, so an id skipped below a round known to have closed is a closed round. Rounds before
        the first one seen are estimated by the runtime (``rounds_missed_before``). Every sold store
        has an owner: that bounds the count from below. It never decreases within a game, because
        strategies read a smaller count as the start of a new auction."""
        known = set(self.closed_rounds) | set(self.missed_rounds)
        seen = known | set(self.open_rounds)
        # Below the round open now, every id is closed when rounds open one at a time. With lots
        # (ZONE_PARALLEL) a lower id may be a round of the open lot whose frame is still to come,
        # so there only ids below a round known closed count: one lot late, never too many.
        upto = max(known, default=0)
        if self.open_rounds and not self.parallel_rounds_seen:
            upto = max(upto, min(self.open_rounds))
        skipped = sum(1 for i in range(min(seen), upto) if i not in seen) if seen else 0
        counted = len(known) + skipped + self.rounds_missed_before
        sold = sum(1 for s in self.stores.values() if s.owner is not None)
        self._rounds_closed_floor = max(self._rounds_closed_floor, counted, sold)
        return self._rounds_closed_floor

    @property
    def auction_complete(self) -> bool:
        # Every store is auctioned once. Counting closed rounds, not only the stores of the CLOSED
        # frames received, the end is recognised after an outage too (then PLAYING is watched for
        # closely, and the first contracts can still be signed before the first tick).
        closed = max(len(self.auctioned_store_ids), self.rounds_closed())
        return self.stores_total > 0 and closed >= self.stores_total and not self.open_rounds

    # ------------------------------------------------------------------ REST snapshots

    def apply_state(self, snap: GameStateSnapshot, *, in_order: bool = False) -> bool:
        """Apply ``GET /game/state``. Returns ``True`` if this is a different game than before.

        ``in_order`` says that the snapshot was asked for after everything already applied here and
        that nothing else was applied while it was awaited, so it cannot be an old answer arriving
        late (the answers of requests made by background tasks can)."""
        new_game = bool(self.stores) and (
            (snap.map_id is not None and self.map_id is not None and snap.map_id != self.map_id)
            or (
                snap.game_name is not None and self.game_name is not None and snap.game_name != self.game_name
            )
        )
        new_game = self._maybe_new_game(snap.phase, force=new_game, in_order=in_order)
        self.phase = snap.phase
        self.tick = max(self.tick, snap.tick) if not new_game else snap.tick
        self.played_out = self.played_out or (self.phase == c.PHASE_FINISHED and self.tick > 0)
        self.map_id = snap.map_id if snap.map_id is not None else self.map_id
        if snap.game_name is not None:
            self.game_name = snap.game_name
            # After FINISHED the server reports default auction settings and no game name (E6):
            # only trust the settings of a game that is identified.
            if snap.auction is not None:
                a = snap.auction
                self.auction = AuctionRules(
                    a.starting_balance,
                    a.round_duration_s,
                    a.poll_interval_ms,
                    a.bid_cooldown_ms,
                    a.max_stores_per_team,
                    a.min_bid,
                    a.max_bid,
                )
        for z in snap.zones:
            zone = self.zones.get(z.id)
            if zone is None:
                self.zones[z.id] = _Zone(z.id, z.name, z.population)
            else:
                zone.name, zone.population = z.name, z.population
        for s in snap.stores:
            store = self.stores.get(s.id)
            if store is None:
                store = self.stores[s.id] = _Store(s.id, s.name, s.rating)
            store.name, store.rating, store.owner = s.name, s.rating, s.owner
            if s.prices is not None and self.me is not None and s.owner == self.me:
                self._apply_own_prices(s.id, s.prices)
        self._apply_zone_stores(snap.zones)
        if snap.lobby_teams is not None:
            self.team_count = max(self.team_count, len(snap.lobby_teams))
        return new_game

    def note_team_count(self, count: int) -> None:
        """Number of teams in the game, learned from the standings when the lobby list is gone."""
        self.team_count = max(self.team_count, count)

    def apply_map(self, data: MapData) -> None:
        if data.store_zones is None:
            return
        for name, zone_names in data.store_zones.items():
            sid = self.store_id(name)
            zone_ids = [self.zone_id(z) for z in zone_names]
            if sid is None or any(z is None for z in zone_ids):
                continue
            self._set_membership(sid, [z for z in zone_ids if z is not None])
            cap = data.store_capacities.get(name)
            if cap is not None:
                self.stores[sid].capacity = cap
        if all(s.zone_ids is not None for s in self.stores.values()):
            for zone in self.zones.values():
                zone.complete = True

    def apply_store_detail(self, detail: StoreDetail) -> None:
        store = self.stores.get(detail.id)
        if store is None:
            return
        store.capacity, store.rating, store.owner = detail.shelf_capacity, detail.rating, detail.owner
        if self.me is not None and detail.owner == self.me:
            if detail.inventory is not None:
                self.stock[detail.id] = sum(detail.inventory.values())
            if detail.prices is not None:
                self._apply_own_prices(detail.id, detail.prices)

    def apply_suppliers(self, suppliers: tuple[ApiSupplier, ...]) -> None:
        skus = {s.sku for s in suppliers}
        if len(skus) > 1 and not self.multiple_products:
            self.multiple_products = True
            event(
                log,
                logging.ERROR,
                "multiple_products_detected",
                products=sorted("/".join(k) for k in skus),
                note="the rules model assumes one product; using the product with the most supplier capacity",
            )
        if skus:
            by_capacity = {k: sum(s.capacity_per_tick for s in suppliers if s.sku == k) for k in skus}
            self.sku = max(sorted(by_capacity), key=lambda k: by_capacity[k])
        self.suppliers = {
            s.id: SupplierInfo(s.id, s.name, s.price_per_unit, s.capacity_per_tick, s.used_capacity)
            for s in suppliers
            if s.sku == self.sku
        }

    # ------------------------------------------------------------------ stream events

    def _maybe_new_game(self, phase: str, *, force: bool = False, in_order: bool = False) -> bool:
        """A lobby after any later phase means the organizer published a new game.

        So does an auction or a playing phase after a game that was played to its end, when the
        message cannot be an old one: the lobby in between was never seen. The server sends no
        event when a game is published, the lobby can be shorter than the interval at which the
        state is polled, and a server that gives every game the same name and map leaves nothing
        else to tell two games apart. Without this the bot kept the finished game's state and its
        tick counter, and decided nothing for the whole of the next game."""
        back_to_lobby = phase == c.PHASE_LOBBY and self.phase in (
            c.PHASE_AUCTION,
            c.PHASE_PLAYING,
            c.PHASE_FINISHED,
        )
        lobby_missed = in_order and self.played_out and phase in (c.PHASE_AUCTION, c.PHASE_PLAYING)
        if not (force or back_to_lobby or lobby_missed):
            return False
        event(log, logging.INFO, "new_game_detected", old_phase=self.phase, new_phase=phase)
        self.reset_game()
        self.generation += 1
        return True

    def apply_leaderboard(self, entries: Sequence[LeaderboardEntry]) -> None:
        """Standings read outside the tick stream: during the auction no tick carries them, and
        they say how much cash each rival has left."""
        if not entries:
            return
        self.standings = tuple(
            Standing(e.team_name, e.score, e.balance, e.total_revenue, e.classification) for e in entries
        )
        self.note_team_count(len(entries))

    def apply_tick(self, ev: TickEvent) -> None:
        self._maybe_new_game(ev.phase, in_order=True)  # the stream delivers its events in order
        self.phase = ev.phase
        self.tick = ev.tick if ev.phase != c.PHASE_LOBBY else 0
        self.played_out = self.played_out or (self.phase == c.PHASE_FINISHED and self.tick > 0)
        self.standings = tuple(
            Standing(e.team_name, e.score, e.balance, e.total_revenue, e.classification)
            for e in ev.leaderboard
        )
        if ev.leaderboard:
            self.team_count = len(ev.leaderboard)
        mine = next((e for e in ev.leaderboard if e.team_name == self.me), None)
        if mine is not None and ev.phase != c.PHASE_LOBBY:
            self.balance = mine.balance

    def apply_market(self, ev: MarketEvent) -> None:
        for m in ev.stores:
            store = self.stores.get(m.store_id)
            if store is None:
                store = self.stores[m.store_id] = _Store(m.store_id, m.store_name, m.rating)
            store.capacity, store.rating = m.shelf_capacity, m.rating
            if self.me is not None:
                store.owner = self.me  # the market event lists exactly the stores we own
            self.stock[m.store_id] = m.used_shelf_space

    def apply_contracts(self, ev: ContractsEvent) -> None:
        """The event carries every live contract, so the mirror is replaced, not patched."""
        self.contracts = {
            k.contract_id: ContractInfo(
                k.contract_id,
                k.supplier_id,
                k.store_id,
                k.quantity_per_tick,
                k.offered_price,
                k.duration_ticks,
                k.start_tick,
                k.end_tick,
                k.status,
            )
            for k in ev.contracts
            if k.status in c.LIVE_CONTRACT_STATUSES
        }

    def apply_zone_stats(self, ev: ZoneStatsEvent) -> None:
        """Authoritative ratings, owners and complete zone membership for every store."""
        members: dict[int, list[int]] = {}
        for z in ev.zones:
            zone = self.zones.get(z.zone_id)
            if zone is None:
                zone = self.zones[z.zone_id] = _Zone(z.zone_id, z.zone_name, z.population)
            zone.population = z.population
            zone.store_ids = {s.store_id for s in z.stores}
            zone.complete = True
            for s in z.stores:
                store = self.stores.get(s.store_id)
                if store is None:
                    store = self.stores[s.store_id] = _Store(s.store_id, s.store_name, s.rating)
                store.rating, store.owner = s.rating, s.owner
                members.setdefault(s.store_id, []).append(z.zone_id)
        for sid, zone_ids in members.items():
            self.stores[sid].zone_ids = set(zone_ids)

    def apply_auction(self, ev: AuctionEvent) -> RoundInfo | None:
        """Track a round. Returns the open round, or ``None`` once it has closed."""
        if ev.restricted and not self.restricted_rounds_seen:
            self.restricted_rounds_seen = True
            event(
                log,
                logging.WARNING,
                "restricted_round_seen",
                round_id=ev.round_id,
                note="unknown semantics in this server version; treated like any other round",
            )
        sid = self.store_id(ev.store_name)
        if sid is not None:
            if ev.shelf_capacity is not None:
                self.stores[sid].capacity = ev.shelf_capacity
            zone_ids = [self.zone_id(z) for z in ev.zone_names]
            if ev.zone_names and all(z is not None for z in zone_ids):
                self._set_membership(sid, [z for z in zone_ids if z is not None])
        if ev.status == c.ROUND_CLOSED:
            self.open_rounds.pop(ev.round_id, None)
            self.missed_rounds.pop(ev.round_id, None)
            self.closed_rounds[ev.round_id] = ev
            if sid is not None:
                self.auctioned_store_ids.add(sid)
            return None
        if ev.round_id in self.closed_rounds or ev.round_id in self.missed_rounds:
            return None  # a late OPEN frame for a round we already know closed
        if self.auction is not None:
            # The server closes every open round before it opens the next ones, so a round that
            # ended by the time this one started has closed, whether or not its CLOSED frame
            # reached us (it does not while the stream is down).
            started_ms = ev.ends_at_epoch_ms - self.auction.round_duration_s * 1000.0
            for old in [r for r in self.open_rounds.values() if r.ends_at_ms <= started_ms]:
                del self.open_rounds[old.round_id]
                self.missed_rounds[old.round_id] = old
                if old.store_id is not None:
                    self.auctioned_store_ids.add(old.store_id)
        if any(rid != ev.round_id for rid in self.open_rounds):
            self.parallel_rounds_seen = True
        rnd = RoundInfo(
            ev.round_id,
            ev.store_name,
            sid,
            ev.shelf_capacity,
            ev.zone_names,
            ev.current_high_bid,
            ev.current_leader,
            ev.ends_at_epoch_ms,
        )
        self.open_rounds[ev.round_id] = rnd
        return rnd

    # ------------------------------------------------------------------ own actions and discoveries

    def note_price_set(self, store_id: int, price: int) -> None:
        self.prices[store_id] = price

    def note_spent(self, amount: int) -> None:
        """Optimistically deduct a payment the server accepted; the next tick's balance confirms it."""
        self.balance -= amount

    def note_duration_limit(self, limit: int) -> None:
        """Record the contract-duration limit read from the server's rejection message."""
        self.max_contract_duration = limit
        if not self.playing_ticks_exact:
            low, high = playing_ticks_range(limit, self.params.max_contract_duration_fraction)
            self.playing_ticks = low
            event(
                log,
                logging.INFO,
                "game_length_inferred",
                duration_limit=limit,
                playing_ticks_low=low,
                playing_ticks_high=high,
            )

    def _apply_own_prices(self, store_id: int, prices: dict[Sku, int]) -> None:
        if self.sku is not None and self.sku in prices:
            self.prices[store_id] = prices[self.sku]
        elif len(prices) == 1:
            self.prices[store_id] = next(iter(prices.values()))

    def _set_membership(self, store_id: int, zone_ids: list[int]) -> None:
        self.stores[store_id].zone_ids = set(zone_ids)
        for zid in zone_ids:
            self.zones[zid].store_ids.add(store_id)

    def _apply_zone_stores(self, zones: Sequence[ZoneSummary]) -> None:
        """Complete zone membership straight from ``GET /game/state``, where the server lists every
        zone's stores. That makes the whole map known before the first auction round, with or
        without map geometry.

        Used only when every zone carries its list and every listed store is one the same response
        describes; otherwise nothing is concluded and membership is learned as before. A store that
        no zone lists stays unknown rather than being taken for a store without customers."""
        if not zones or any(z.store_ids is None for z in zones):
            return
        listed = {z.id: z.store_ids or () for z in zones}
        if any(sid not in self.stores for ids in listed.values() for sid in ids):
            return
        members: dict[int, set[int]] = {}
        for zone_id, ids in listed.items():
            zone = self.zones[zone_id]
            zone.store_ids = set(ids)
            zone.complete = True
            for sid in ids:
                members.setdefault(sid, set()).add(zone_id)
        for sid, zone_ids in members.items():
            self.stores[sid].zone_ids = zone_ids

    # ------------------------------------------------------------------ observation

    def observation(self) -> Observation:
        if self.me is None:
            raise RuntimeError("team identity unknown: call GET /teams/me first")
        stores = {
            s.id: StoreInfo(
                s.id,
                s.name,
                s.capacity,
                None if s.zone_ids is None else tuple(sorted(s.zone_ids)),
                s.owner,
                s.rating,
            )
            for s in self.stores.values()
        }
        zones = {
            z.id: ZoneInfo(z.id, z.name, z.population, tuple(sorted(z.store_ids)), z.complete)
            for z in self.zones.values()
        }
        own = {}
        for sid in self.my_store_ids():
            capacity = self.stores[sid].capacity
            if capacity is None:
                continue  # without the shelf size we cannot plan supply for it yet
            own[sid] = OwnStore(sid, self.stock.get(sid, 0), self.prices.get(sid), capacity)
        return Observation(
            me=self.me,
            phase=self.phase,
            tick=self.tick,
            balance=self.balance,
            auction=self.auction,
            team_count=self.team_count,
            stores=stores,
            zones=zones,
            suppliers=dict(self.suppliers),
            own=own,
            contracts=tuple(sorted(self.contracts.values(), key=lambda k: k.id)),
            standings=self.standings,
            params=self.params,
            max_contract_duration=self.max_contract_duration,
            playing_ticks=self.playing_ticks,
            playing_ticks_exact=self.playing_ticks_exact,
            open_rounds=tuple(sorted(self.open_rounds.values(), key=lambda r: r.round_id)),
            rounds_closed=self.rounds_closed(),
            auctioned_store_ids=frozenset(self.auctioned_store_ids),
            closing_bids=tuple(ev.current_high_bid for ev in self.closed_rounds.values()),
            closing_prices={
                sid: ev.current_high_bid
                for ev in self.closed_rounds.values()
                if (sid := self.store_id(ev.store_name)) is not None
            },
        )
