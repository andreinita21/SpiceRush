"""Measurement tools shared by the Opus opponents.

Nothing in here decides anything: these are the game's own formulas applied to what an observation
shows, so that each bot can spend its code on policy. Everything is built from the organizers'
rules (``spicebot.rules.formulas`` is a line-by-line port of the server) and from the
:class:`~spicebot.core.model.Observation`; nothing is imported from ``spicebot.strategy`` apart from
what :class:`~spicebot.sim.opponents.base.BaseOpponent` already brings.

Pieces:

* :class:`Horizon`: how many ticks the game still has, from the announced length, from the
  contract-duration limit (which encodes the length) or from a prior;
* customer and demand arithmetic for a store, with a rating that can be changed for what-if
  questions (:func:`store_zones`, :func:`zone_rows`, :func:`willing_units`);
* :class:`SalesWatch`: after every tick, what each of our stores sold, how much its customers wanted,
  and therefore how much of its rating change came from price; from that, the sales-weighted
  average price of its zone, which rivals never publish;
* contract arithmetic: what a contract will deliver and when, and what cancelling returns.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from spicebot.core.model import ContractInfo, Observation
from spicebot.rules.formulas import (
    allocate_stock,
    contract_refund,
    customers_for,
    demand_fraction,
    demand_pool,
    fulfillment_delta,
    jround,
    playing_ticks_range,
    reservation_price,
)

#: A rating closer than this to a bound is treated as clamped: its change hides the price signal.
CLAMP_EPS = 1e-6


# --------------------------------------------------------------------------- game length


@dataclass(frozen=True, slots=True)
class Horizon:
    """The game's end as far as it can be known now.

    ``low`` and ``high`` are the first and last tick the game can end on; ``remaining`` is the
    expected number of ticks still to be played after the current one."""

    low: int
    high: int
    known: bool

    @classmethod
    def of(cls, obs: Observation, prior_ticks: int) -> Horizon:
        if obs.playing_ticks is not None and obs.playing_ticks_exact:
            return cls(obs.playing_ticks, obs.playing_ticks, True)
        if obs.max_contract_duration is not None:
            low, high = playing_ticks_range(
                obs.max_contract_duration, obs.params.max_contract_duration_fraction
            )
            if obs.playing_ticks is not None:
                low = max(low, obs.playing_ticks)
                high = max(high, low)
            return cls(low, high, True)
        if obs.playing_ticks is not None:  # a lower bound without its range
            return cls(obs.playing_ticks, obs.playing_ticks, True)
        # Nothing known (auction phase of a game whose length is not announced). A game that has
        # already outlived the prior is assumed to go on for a while longer.
        end = max(prior_ticks, obs.tick + max(10, obs.tick // 4))
        return cls(end, end, False)

    def remaining(self, tick: int) -> float:
        return max(0.0, (self.low + self.high) / 2.0 - tick)

    def surely_left(self, tick: int) -> int:
        """Ticks that will certainly still be played after ``tick``."""
        return max(0, self.low - tick)


# --------------------------------------------------------------------------- demand


def store_zones(obs: Observation, store_id: int | None, zone_names: Sequence[str] = ()) -> list[int]:
    """Zones a store serves: from the map if published, else from the names in its auction round."""
    if store_id is not None:
        store = obs.stores.get(store_id)
        if store is not None and store.zone_ids is not None:
            return sorted(store.zone_ids)
    by_name = {z.name: z.id for z in obs.zones.values()}
    return sorted(by_name[n] for n in zone_names if n in by_name)


@dataclass(frozen=True, slots=True)
class ZoneRow:
    """One zone as seen from one store: its customers and demand pool next tick, and the owned
    rival stores sharing it (with their ratings)."""

    zone_id: int
    population: int
    customers: int
    pool: int
    rival_ids: tuple[int, ...]
    rival_rating: float


def zone_rows(obs: Observation, store_id: int, *, rating: float | None = None) -> list[ZoneRow] | None:
    """Customers per served zone for the next tick, in zone-id order (the server's order).

    ``rating`` replaces the store's own rating (a what-if). The store is counted as owned even if it
    is not (used to value a store at auction). ``None`` if its zones are unknown."""
    store = obs.stores.get(store_id)
    if store is None or store.zone_ids is None:
        return None
    mine = store.rating if rating is None else rating
    rows: list[ZoneRow] = []
    for zone_id in sorted(store.zone_ids):
        zone = obs.zones.get(zone_id)
        if zone is None:
            return None
        rivals = tuple(
            i for i in zone.store_ids if i != store_id and i in obs.stores and obs.stores[i].owner is not None
        )
        rival_rating = sum(obs.stores[i].rating for i in rivals)
        customers = customers_for(zone.population, mine, mine + rival_rating, len(rivals) + 1)
        rows.append(
            ZoneRow(
                zone_id,
                zone.population,
                customers,
                demand_pool(customers, obs.params.demand_per_customer),
                rivals,
                rival_rating,
            )
        )
    return rows


def willing_per_zone(rows: Sequence[ZoneRow], price: int, obs: Observation) -> list[int]:
    fraction = demand_fraction(price, obs.params.demand_elasticity_k, obs.wholesale_mean)
    return [min(jround(r.pool * fraction), r.pool) for r in rows]


def willing_units(rows: Sequence[ZoneRow], price: int, obs: Observation) -> int:
    return sum(willing_per_zone(rows, price, obs))


def reservation(obs: Observation) -> float:
    return reservation_price(obs.params.demand_elasticity_k, obs.wholesale_mean)


def sell_out_price(rows: Sequence[ZoneRow], stock: int, obs: Observation) -> int:
    """Lowest price at which customers want no more than ``stock`` units."""
    lo, hi = 1, max(1, math.ceil(reservation(obs)) + 1)
    while lo < hi:
        mid = (lo + hi) // 2
        if willing_units(rows, mid, obs) <= stock:
            hi = mid
        else:
            lo = mid + 1
    return lo


def rating_share_slope(rows: Sequence[ZoneRow], rating: float) -> float:
    """Extra customers per extra rating point, summed over the store's zones (zones it holds alone
    give nothing: all their customers are already its own)."""
    slope = 0.0
    for r in rows:
        if r.rival_rating <= 0:
            continue
        total = rating + r.rival_rating
        slope += r.population * r.rival_rating / (total * total)
    return slope


# --------------------------------------------------------------------------- what last tick did


@dataclass(slots=True)
class _Before:
    """What one of our stores looked like when we last decided (the state the tick started from)."""

    tick: int
    rating: float
    stock: int
    capacity: int
    price: int
    arriving: int
    rows: list[ZoneRow]


@dataclass(frozen=True, slots=True)
class TickReading:
    """What one store did on the last tick, reconstructed from the public ratings and our own books."""

    tick: int
    price: int
    sold: int
    willing: int
    #: Units sold per zone (same order as the store's zones) and whether a rival shared the zone.
    sold_by_zone: tuple[int, ...]
    contested: tuple[bool, ...]
    fulfillment_delta: float
    #: Rating change that came from price; ``None`` when a clamp hid it.
    price_delta: float | None
    #: Sales-weighted average price of each contested zone, as implied by ``price_delta``.
    zone_average: Mapping[int, float]


class SalesWatch:
    """Reconstructs every tick's sales and price signal of our stores.

    Call :meth:`read` at the start of a decision (it compares the new observation with what was
    remembered) and :meth:`remember` at the end, with the prices and deliveries the tick will see.
    The sales follow from our stock books; the willing demand from the published ratings, which are
    exactly what the server used; the price part of the rating change from the rest of the change.
    """

    def __init__(self) -> None:
        self._before: dict[int, _Before] = {}
        self.last: dict[int, TickReading] = {}

    def read(self, obs: Observation) -> dict[int, TickReading]:
        out: dict[int, TickReading] = {}
        p = obs.params
        for sid, before in self._before.items():
            own = obs.own.get(sid)
            store = obs.stores.get(sid)
            if own is None or store is None or obs.tick != before.tick + 1:
                continue
            delivered = min(before.arriving, max(0, before.capacity - before.stock))
            sold = max(0, before.stock + delivered - own.stock)
            wanted = willing_per_zone(before.rows, before.price, obs)
            willing = sum(wanted)
            shelf = before.stock + delivered
            by_zone = (
                tuple(allocate_stock(min(shelf, willing), wanted)) if willing else tuple(0 for _ in wanted)
            )
            contested = tuple(bool(r.rival_ids) for r in before.rows)
            fd = fulfillment_delta(willing, sold, p)
            raw = before.rating + fd
            clamped = (
                store.rating >= p.max_rating - CLAMP_EPS
                or store.rating <= p.min_rating + CLAMP_EPS
                or raw >= p.max_rating - CLAMP_EPS
                or raw <= p.min_rating + CLAMP_EPS
            )
            pd = None if clamped else store.rating - before.rating - fd
            averages: dict[int, float] = {}
            if pd is not None and sold > 0 and before.price > 0 and p.rating_delta_scale > 0:
                weight = sum(s for s, c in zip(by_zone, contested, strict=True) if c) / sold
                if weight > 0:
                    gap = pd / (p.rating_delta_scale * weight)  # (avg - price) / avg, shared by the zones
                    if gap < 0.95:
                        avg = before.price / (1.0 - gap)
                        for row, s in zip(before.rows, by_zone, strict=True):
                            if row.rival_ids and s > 0:
                                averages[row.zone_id] = avg
            out[sid] = TickReading(
                obs.tick, before.price, sold, willing, by_zone, contested, fd, pd, averages
            )
        self.last = out
        return out

    def remember(
        self,
        obs: Observation,
        prices: Mapping[int, int],
        arriving: Mapping[int, int],
    ) -> None:
        """``prices``: the price each store will sell at next tick; ``arriving``: units its active
        contracts (after our cancellations) will try to deliver next tick."""
        self._before = {}
        for sid, own in obs.own.items():
            store = obs.stores.get(sid)
            rows = zone_rows(obs, sid)
            if store is None or rows is None:
                continue
            price = prices.get(sid, own.price or 0)
            self._before[sid] = _Before(
                obs.tick, store.rating, own.stock, own.capacity, price, arriving.get(sid, 0), rows
            )


# --------------------------------------------------------------------------- contracts


def delivers_at(c: ContractInfo, tick: int) -> bool:
    """Whether an ACTIVE contract delivers on ``tick`` (it delivers from ``start + 1`` to ``end``)."""
    return c.active and c.start_tick is not None and c.start_tick < tick <= c.end_tick


def arriving(obs: Observation, store_id: int, ahead: int, skip: Iterable[int] = ()) -> int:
    """Units our active contracts deliver to ``store_id`` on tick ``obs.tick + ahead``."""
    excluded = set(skip)
    tick = obs.tick + ahead
    return sum(
        c.qty
        for c in obs.contracts
        if c.store_id == store_id and c.id not in excluded and delivers_at(c, tick)
    )


def refund_now(c: ContractInfo, obs: Observation) -> int:
    return contract_refund(
        offered_price=c.price,
        quantity_per_tick=c.qty,
        duration_ticks=c.duration,
        start_tick=c.start_tick,
        end_tick=c.end_tick,
        current_tick=obs.tick,
        penalty_percent=obs.params.contract_cancel_penalty_percent,
    )


def cost_per_delivery(duration: int, penalty_percent: float, *, cancel_early: bool) -> float:
    """Price paid per unit actually delivered, as a multiple of the offered price.

    A contract of ``duration`` ticks delivers ``duration - 1`` times. Cancelled one tick before its
    end it delivers ``duration - 2`` times and returns two ticks' worth less the penalty."""
    if duration < 2:
        return math.inf
    if cancel_early and duration >= 3:
        kept = 2.0 * (1.0 - penalty_percent / 100.0)
        return (duration - kept) / (duration - 2)
    return duration / (duration - 1)


def rival_cash_ceiling(obs: Observation) -> int:
    """The most any rival that can still buy a store could pay right now."""
    if obs.auction is None:
        return 0
    cap = obs.auction.max_stores_per_team
    owned: dict[str, int] = {}
    for s in obs.stores.values():
        if s.owner is not None:
            owned[s.owner] = owned.get(s.owner, 0) + 1
    best = 0
    for st in obs.standings:
        if st.team != obs.me and owned.get(st.team, 0) < cap:
            best = max(best, st.balance)
    return best


def teams_with_slots(obs: Observation) -> list[tuple[str, int, int]]:
    """``(team, open slots, cash)`` of every rival that can still buy a store."""
    if obs.auction is None:
        return []
    cap = obs.auction.max_stores_per_team
    owned: dict[str, int] = {}
    for s in obs.stores.values():
        if s.owner is not None:
            owned[s.owner] = owned.get(s.owner, 0) + 1
    return [
        (st.team, cap - owned.get(st.team, 0), st.balance)
        for st in obs.standings
        if st.team != obs.me and owned.get(st.team, 0) < cap
    ]
