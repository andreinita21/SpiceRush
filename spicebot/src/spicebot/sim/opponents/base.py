"""Common ground for simulated opponents.

An opponent is an :class:`~spicebot.core.model.Agent`: it sees the same :class:`Observation` a
real participant would and returns bids and actions. Nothing here gives opponents information or
powers that the real API does not give every team.

:class:`BaseOpponent` supplies the bookkeeping every strategy needs (what is on its way to a
shelf, which contract length is legal, how to split an order across suppliers that have room) so
that each concrete opponent can concentrate on what makes it different: how it values and bids for
stores, how it prices, how much it stocks and how it reacts to others.
"""

from __future__ import annotations

import math
import random
from collections.abc import Iterable, Sequence

from spicebot.api.contract import MAX_RETAIL_PRICE, PHASE_AUCTION, PHASE_PLAYING
from spicebot.core.model import (
    Action,
    CancelContract,
    ContractInfo,
    Observation,
    RoundInfo,
    SetPrice,
    SubmitContract,
    SupplierInfo,
)
from spicebot.rules.formulas import reservation_price
from spicebot.strategy.forecast import best_price, closed_price, total_willing, zone_pools


class BaseOpponent:
    #: Short identifier used in tournament tables.
    name = "base"
    #: One line on what distinguishes this strategy.
    description = ""

    def __init__(self, rng: random.Random) -> None:
        self.rng = rng

    # ------------------------------------------------------------------ the Agent protocol

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        return None

    def actions(self, obs: Observation) -> Sequence[Action]:
        if obs.phase == PHASE_AUCTION:
            return self.auction_phase_actions(obs)
        if obs.phase == PHASE_PLAYING:
            return self.playing_actions(obs)
        return []

    def auction_phase_actions(self, obs: Observation) -> Sequence[Action]:
        """Called whenever a round closes. By default nothing: most simple bots forget to price."""
        return []

    def playing_actions(self, obs: Observation) -> Sequence[Action]:
        return []

    # ------------------------------------------------------------------ auction helpers

    @staticmethod
    def owned(obs: Observation) -> int:
        return len(obs.my_store_ids)

    @staticmethod
    def slots_left(obs: Observation) -> int:
        return 0 if obs.auction is None else max(0, obs.auction.max_stores_per_team - len(obs.my_store_ids))

    @staticmethod
    def rounds_to_come(obs: Observation) -> int:
        """Stores that have not been offered yet (excluding the rounds open right now)."""
        return max(0, len(obs.stores) - obs.rounds_closed - len(obs.open_rounds))

    @staticmethod
    def rival_open_slots(obs: Observation) -> int:
        if obs.auction is None:
            return 0
        taken = sum(1 for s in obs.stores.values() if s.owner not in (None, obs.me))
        return max(0, (obs.team_count - 1) * obs.auction.max_stores_per_team - taken)

    @staticmethod
    def round_population(obs: Observation, rnd: RoundInfo) -> int:
        """Total population of the zones the store on offer serves."""
        by_name = {z.name: z.population for z in obs.zones.values()}
        return sum(by_name.get(name, 0) for name in rnd.zone_names)

    @staticmethod
    def expected_customers(obs: Observation, rnd: RoundInfo) -> float:
        """Zone population divided by the stores currently owned there plus this one."""
        by_name = {z.name: z for z in obs.zones.values()}
        total = 0.0
        for name in rnd.zone_names:
            zone = by_name.get(name)
            if zone is None:
                continue
            rivals = sum(
                1
                for sid in zone.store_ids
                if sid != rnd.store_id and sid in obs.stores and obs.stores[sid].owner
            )
            total += zone.population / (1 + rivals)
        return total

    def legal_bid(self, obs: Observation, rnd: RoundInfo, amount: float) -> int | None:
        """Round ``amount`` to a bid the server would accept right now, or ``None``."""
        rules = obs.auction
        if rules is None or rnd.leader == obs.me or self.slots_left(obs) <= 0:
            return None
        bid = min(int(amount), rules.max_bid, obs.balance)
        if bid < rules.min_bid or bid <= rnd.high_bid:
            return None
        return bid

    # ------------------------------------------------------------------ demand and price helpers

    @staticmethod
    def pools(obs: Observation, store_id: int) -> list[int] | None:
        return zone_pools(obs, store_id)

    def willing(self, obs: Observation, store_id: int, price: int) -> int:
        pools = zone_pools(obs, store_id)
        return 0 if pools is None else total_willing(pools, price, obs.params, obs.wholesale_mean)

    @staticmethod
    def reservation(obs: Observation) -> float:
        return reservation_price(obs.params.demand_elasticity_k, obs.wholesale_mean)

    @staticmethod
    def closed(obs: Observation, factor: float = 2.0) -> int:
        """A price nobody pays, for an empty shelf."""
        return closed_price(obs.params, obs.wholesale_mean, factor, MAX_RETAIL_PRICE)

    @staticmethod
    def clamp_price(price: float) -> int:
        return max(1, min(MAX_RETAIL_PRICE, round(price)))

    def profit_price(
        self, obs: Observation, store_id: int, unit_cost: float, stock: int | None = None
    ) -> int | None:
        """One-tick profit-maximising price for this store (``stock`` limits the units)."""
        pools = zone_pools(obs, store_id)
        if not pools:
            return None
        plan = best_price(
            pools,
            stock=stock,
            unit_cost=unit_cost,
            params=obs.params,
            wholesale_mean=obs.wholesale_mean,
            max_price=MAX_RETAIL_PRICE,
        )
        return None if plan is None else plan[0]

    # ------------------------------------------------------------------ supply helpers

    @staticmethod
    def contracts_for(obs: Observation, store_id: int, exclude: Iterable[int] = ()) -> list[ContractInfo]:
        skip = set(exclude)
        return [c for c in obs.contracts if c.store_id == store_id and c.id not in skip]

    @staticmethod
    def arriving_next(obs: Observation, store_id: int) -> int:
        """Units active contracts will try to deliver on the next tick."""
        return sum(
            c.qty for c in obs.contracts if c.store_id == store_id and c.active and c.end_tick >= obs.tick + 1
        )

    def stock_next(self, obs: Observation, store_id: int) -> int:
        """Shelf stock when customers arrive next tick."""
        own = obs.own.get(store_id)
        if own is None:
            return 0
        return min(own.capacity, own.stock + self.arriving_next(obs, store_id))

    @staticmethod
    def pipeline(obs: Observation, store_id: int, ahead: int = 2, exclude: Iterable[int] = ()) -> int:
        """Units per tick from live contracts that will still deliver ``ahead`` ticks from now.

        A contract signed now first delivers two ticks from now, so ``ahead=2`` is what a new order
        has to top up."""
        skip = set(exclude)
        return sum(
            c.qty
            for c in obs.contracts
            if c.store_id == store_id and c.id not in skip and c.end_tick >= obs.tick + ahead
        )

    @staticmethod
    def cheapest_price(obs: Observation) -> int:
        return min((s.price for s in obs.suppliers.values()), default=0)

    def unit_cost(self, obs: Observation, store_id: int) -> float:
        """Average price paid on this store's live contracts (or the cheapest list price), spread
        over the ticks that actually deliver (a contract of D ticks delivers D - 1 times)."""
        cs = self.contracts_for(obs, store_id)
        qty = sum(c.qty for c in cs)
        base = sum(c.price * c.qty for c in cs) / qty if qty else float(self.cheapest_price(obs))
        d = obs.max_contract_duration or 2
        return base * d / max(1, d - 1)

    @staticmethod
    def legal_duration(obs: Observation, wanted: int | None = None) -> int | None:
        """A contract length the server accepts and that can still deliver, or ``None``.

        ``wanted`` is capped by the server's limit and, when the game length is known exactly, by
        the ticks that remain. Lengths below 2 never deliver and are refused here."""
        longest = obs.max_contract_duration
        if longest is None or longest < 2:
            return None
        d = longest if wanted is None else max(2, min(wanted, longest))
        if obs.playing_ticks is not None and obs.playing_ticks_exact:
            if obs.tick + 2 > obs.playing_ticks:
                return None
            d = min(d, max(2, obs.playing_ticks + 1 - obs.tick))
        return d if d >= 2 else None

    @staticmethod
    def by_price(obs: Observation) -> list[SupplierInfo]:
        return sorted(obs.suppliers.values(), key=lambda s: (s.price, s.id))

    def order(
        self,
        obs: Observation,
        store_id: int,
        qty: int,
        *,
        duration: int,
        budget: int,
        extra: int = 0,
        suppliers: Sequence[SupplierInfo] | None = None,
        claimed: dict[int, int] | None = None,
        min_chunk: int = 1,
        ignore_room: bool = False,
    ) -> list[SubmitContract]:
        """Legal contracts for ``qty`` units per tick, split over ``suppliers`` in the given order.

        ``extra`` is added to each supplier's listed price (queue priority). ``claimed`` tracks the
        capacity this decision has already asked for, so several stores do not count the same room
        twice; pass the same dict for every call within one tick. With ``ignore_room`` the order
        goes to the first supplier regardless of free capacity (it may then wait in the queue).
        The total cost never exceeds ``budget``.
        """
        if claimed is None:
            claimed = {}
        out: list[SubmitContract] = []
        left, spent = qty, 0
        for sup in suppliers if suppliers is not None else self.by_price(obs):
            if left < min_chunk:
                break
            offer = sup.price + max(0, extra)
            room = sup.capacity if ignore_room else sup.free - claimed.get(sup.id, 0)
            affordable = (budget - spent) // (offer * duration) if offer > 0 else left
            chunk = min(left, room, sup.capacity, affordable)
            if chunk < max(1, min_chunk):
                continue
            order = SubmitContract(sup.id, store_id, chunk, offer, duration)
            out.append(order)
            spent += order.cost
            claimed[sup.id] = claimed.get(sup.id, 0) + chunk
            left -= chunk
        return out

    def stale_queued(self, obs: Observation, patience: int, seen: dict[int, int]) -> list[CancelContract]:
        """Cancellations for contracts stuck in a supplier queue for ``patience`` ticks or about to
        expire there worthless. ``seen`` is the caller's memory (contract id -> first tick seen queued)."""
        live = {c.id for c in obs.contracts}
        for cid in [k for k in seen if k not in live]:
            del seen[cid]
        out = []
        for c in obs.contracts:
            if c.active:
                seen.pop(c.id, None)
                continue
            since = seen.setdefault(c.id, obs.tick)
            if obs.tick - since >= patience or c.end_tick - obs.tick <= 1:
                out.append(CancelContract(c.id))
        return out

    def set_price(self, obs: Observation, store_id: int, price: float) -> list[SetPrice]:
        """A price change, only if it differs from the price in force."""
        own = obs.own.get(store_id)
        p = self.clamp_price(price)
        return [] if own is None or own.price == p else [SetPrice(store_id, p)]

    @staticmethod
    def spare_cash(obs: Observation, keep: float = 0.0) -> int:
        return max(0, math.floor(obs.balance - keep))
