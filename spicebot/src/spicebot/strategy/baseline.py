"""Baseline strategy: simple, robust and fully driven by configuration.

It is the yardstick every later improvement is measured against, and the fallback if a smarter
strategy cannot decide in time. What it does:

* **Auction** - bids only in the final moments of a round (rivals cannot react), never more than
  a share of spendable cash, and pays whatever it takes when not winning would mean ending the
  auction with no store at all (a DNQ outranks every other loss).
* **Pricing** - each tick, the price that maximises that tick's profit given the stock that will
  be on the shelf; with an empty shelf, a price above the reservation price so that no demand
  goes unserved and the rating is not punished.
* **Supply** - keeps incoming deliveries close to expected sales, re-orders two ticks ahead of
  expiry, cancels supply that queues for too long or clearly exceeds demand.

Deliberately missing (to be added and measured in later phases): pricing for future rating,
reading rivals, cancel-before-expiry savings, queue-priority premiums.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from spicebot.api.contract import MAX_RETAIL_PRICE, PHASE_AUCTION, PHASE_PLAYING
from spicebot.config import parse_section, setting
from spicebot.core.model import (
    Action,
    CancelContract,
    ContractInfo,
    Observation,
    RoundInfo,
    SetPrice,
    SubmitContract,
)
from spicebot.rules.formulas import FIRST_DELIVERY_AFTER_TICKS, SHORTEST_DELIVERING_DURATION
from spicebot.strategy.forecast import best_price, closed_price, zone_pools


@dataclass(frozen=True, slots=True)
class BaselineConfig:
    reserve_ticks: float = setting(ge=0)
    share_first: float = setting(gt=0, le=1)
    share_next: float = setting(gt=0, le=1)
    must_win_share: float = setting(gt=0, le=1)
    urgent_markup: float = setting(ge=1)
    safety_rounds: int = setting(ge=0)
    raise_fraction: float = setting(ge=0, le=1)
    min_quality: float = setting(ge=0, le=1)
    closed_price_factor: float = setting(gt=1)
    supply_margin: float = setting(ge=0, le=1)
    reorder_tolerance: float = setting(ge=0, le=1)
    oversupply_tolerance: float = setting(ge=0)
    buffer_ticks: float = setting(ge=0)
    max_cash_share: float = setting(gt=0, le=1)
    min_duration: int = setting(ge=SHORTEST_DELIVERING_DURATION)
    queue_patience_ticks: int = setting(ge=1)
    min_order_qty: int = setting(ge=1)
    fair_share_factor: float = setting(gt=0)
    queue_premium: int = setting(ge=0)
    contention_factor: float = setting(ge=0)
    trim_waste_share: float = setting(gt=0, le=1)
    evidence_premium: int = setting(ge=0)
    evidence_memory: int = setting(ge=1)

    @classmethod
    def from_strategy(cls, strategy: Mapping[str, Any]) -> BaselineConfig:
        return parse_section("strategy.baseline", cls, strategy.get("baseline", {}))


class BaselineAgent:
    name = "baseline"

    def __init__(self, cfg: BaselineConfig) -> None:
        self.cfg = cfg
        self._queued_since: dict[int, int] = {}
        # supplier id -> last tick one of our contracts was still queued there a tick after it could
        # first have activated: the evidence that list + queue_premium loses that supplier's queue
        self._queue_lost: dict[int, int] = {}
        self._seen_tick = -1

    # ------------------------------------------------------------------ auction

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        rules = obs.auction
        if rules is None or not final or rnd.leader == obs.me:
            return None
        owned = len(obs.my_store_ids)
        if owned >= rules.max_stores_per_team:
            return None

        still_to_come = len(obs.stores) - obs.rounds_closed - len(obs.open_rounds)
        rival_slots = self._rival_open_slots(obs)
        urgent = owned == 0 and still_to_come < self.cfg.safety_rounds
        plentiful = still_to_come - rival_slots >= 1  # stores will be left over even if every rival fills up

        spendable = obs.balance - self._reserve(obs, owned + 1)
        if spendable < rules.min_bid and owned == 0:
            spendable = obs.balance  # a store with thin working capital still beats no store

        if owned == 0:
            share = self.cfg.share_first
            if urgent:
                share = self.cfg.must_win_share
            elif not plentiful:
                pressure = 1.0 - still_to_come / max(1, rival_slots)
                share += (self.cfg.must_win_share - share) * max(0.0, min(1.0, pressure))
        else:
            share = self.cfg.share_next

        quality = self._quality(obs, rnd)
        if not urgent:
            if quality < self._min_quality(obs, owned) and (plentiful or owned > 0):
                return None
            share *= quality
        limit = min(math.floor(spendable * share), rules.max_bid, obs.balance)
        if owned > 0 or (plentiful and not urgent):
            # Cash says what we can pay, not what the store is worth. A first store that may be
            # the only way to avoid a DNQ is exempt: there the alternative is worth nothing.
            worth = self._worth(obs, rnd)
            if worth is not None:
                limit = min(limit, worth)

        step = max(1, round(limit * self.cfg.raise_fraction))
        target = self._sealed_target(obs, rnd, step)
        if urgent:
            # We must not leave empty-handed, but the budget is a ceiling, not the bid: aim above
            # what winning has cost so far in this auction, which is the evidence we have of what
            # rivals are prepared to pay in the final moments of a round.
            target = max(target, math.ceil(self.cfg.urgent_markup * max(obs.closing_bids, default=0)))
        amount = min(limit, max(rules.min_bid, target))
        if amount < rules.min_bid or amount <= rnd.high_bid:
            return None
        return amount

    def _min_quality(self, obs: Observation, owned: int) -> float:
        """How good a store must be, relative to the best still obtainable, to be worth a bid."""
        return self.cfg.min_quality

    def _worth(self, obs: Observation, rnd: RoundInfo) -> int | None:
        """The most this store is worth paying, or ``None`` for no such limit. The baseline has
        no estimate of what a store earns and bids by its cash alone."""
        return None

    def _sealed_target(self, obs: Observation, rnd: RoundInfo, step: int) -> int:
        """The amount to aim for in the last moments, before the ceiling is applied."""
        return rnd.high_bid + step

    def _rival_open_slots(self, obs: Observation) -> int:
        if obs.auction is None:
            return 0
        owned_by_rivals = sum(1 for s in obs.stores.values() if s.owner not in (None, obs.me))
        return max(0, (obs.team_count - 1) * obs.auction.max_stores_per_team - owned_by_rivals)

    def _myopic_demand_fraction(self, obs: Observation) -> float:
        """Share of the demand pool that buys at the one-tick profit-maximising price when the unit
        cost is about the mean supplier price: (k - 1) / (2k), from the linear demand curve."""
        k = obs.params.demand_elasticity_k
        return max(0.0, (k - 1.0) / (2.0 * k)) if k > 0 else 0.0

    def _reserve(self, obs: Observation, stores: int) -> int:
        """Working capital to keep after the auction: a few ticks of supply for ``stores`` stores."""
        if obs.auction is None or not obs.stores:
            return 0
        ownable = min(len(obs.stores), max(1, obs.team_count) * obs.auction.max_stores_per_team)
        population = sum(z.population for z in obs.zones.values())
        units = (
            population / max(1, ownable) * obs.params.demand_per_customer * self._myopic_demand_fraction(obs)
        )
        return math.ceil(self.cfg.reserve_ticks * units * obs.wholesale_mean * stores)

    def _appeal(self, obs: Observation, zone_names: Sequence[str], store_id: int | None) -> float:
        """Customers the store can expect: zone population over the owners expected in each zone."""
        by_name = {z.name: z for z in obs.zones.values()}
        remaining = max(1, len(obs.stores) - len(obs.auctioned_store_ids) - 1)
        fill = min(
            1.0, self._rival_open_slots(obs) / remaining
        )  # chance that a store still to come finds an owner
        total = 0.0
        for name in zone_names:
            zone = by_name.get(name)
            if zone is None:
                continue
            rivals = 0.0
            for sid in zone.store_ids:
                if sid == store_id or sid not in obs.stores:
                    continue
                other = obs.stores[sid]
                if other.owner is not None:
                    rivals += 1.0
                elif sid not in obs.auctioned_store_ids:
                    rivals += fill
            total += zone.population / (1.0 + rivals)
        return total

    def _quality(self, obs: Observation, rnd: RoundInfo) -> float:
        """This store's appeal relative to the best store that is still obtainable (1.0 = best)."""
        mine = self._appeal(obs, rnd.zone_names, rnd.store_id)
        zone_name = {z.id: z.name for z in obs.zones.values()}
        best = mine
        for store in obs.stores.values():
            if store.owner is not None or store.zone_ids is None or store.id in obs.auctioned_store_ids:
                continue
            best = max(
                best, self._appeal(obs, [zone_name[z] for z in store.zone_ids if z in zone_name], store.id)
            )
        return mine / best if best > 0 else 1.0

    # ------------------------------------------------------------------ pricing and supply

    def actions(self, obs: Observation) -> Sequence[Action]:
        closed = closed_price(obs.params, obs.wholesale_mean, self.cfg.closed_price_factor, MAX_RETAIL_PRICE)
        if obs.phase == PHASE_AUCTION:
            # Shelves are empty until the second tick: make sure no store opens the game unpriced.
            return [
                SetPrice(sid, closed)
                for sid in obs.my_store_ids
                if sid in obs.own and obs.own[sid].price is None
            ]
        if obs.phase != PHASE_PLAYING:
            return []
        if obs.tick < self._seen_tick:
            # A new game with the same agent object (the live bot builds its strategy once and plays
            # every round with it): the queues of the previous game say nothing about this one.
            # Found on branch apex-predator (6d0da73), where it cost about 3% in rounds 2 and 3.
            self._queued_since, self._queue_lost = {}, {}
        self._seen_tick = obs.tick

        cancels: list[Action] = []
        prices: list[Action] = []
        orders: list[Action] = []
        budget = math.floor(obs.balance * self.cfg.max_cash_share)
        claimed: dict[int, int] = {}  # supplier -> capacity our queued and new orders will take
        cancelled_ids: set[int] = set()
        live_ids = {c.id for c in obs.contracts}
        self._queued_since = {cid: t for cid, t in self._queued_since.items() if cid in live_ids}

        for c in obs.contracts:
            if c.active:
                self._queued_since.pop(c.id, None)
                continue
            if obs.tick >= c.end_tick - c.duration + FIRST_DELIVERY_AFTER_TICKS:  # could have activated a tick ago
                self._queue_lost[c.supplier_id] = obs.tick
            since = self._queued_since.setdefault(c.id, obs.tick)
            waited_too_long = obs.tick - since >= self.cfg.queue_patience_ticks
            about_to_expire = c.end_tick - obs.tick <= 1  # at end_tick a queued contract is lost entirely
            cannot_deliver = c.end_tick - (obs.tick + 1) < 1
            if waited_too_long or about_to_expire or cannot_deliver:
                cancels.append(CancelContract(c.id))
                cancelled_ids.add(c.id)
            else:
                claimed[c.supplier_id] = claimed.get(c.supplier_id, 0) + c.qty

        for contract_id in self._retire(obs, cancelled_ids):
            cancels.append(CancelContract(contract_id))
            cancelled_ids.add(contract_id)

        market = self._market_demand(obs)
        plans: list[tuple[int, int, int]] = []  # (store id, shortfall, demand) for stores that need supply
        our_demand = 0
        for store_id in obs.my_store_ids:
            own = obs.own.get(store_id)
            if own is None:
                continue
            contracts = [c for c in obs.contracts if c.store_id == store_id and c.id not in cancelled_ids]
            pools = zone_pools(obs, store_id)
            if pools is None:
                # Membership unknown: we cannot size demand. Never leave an empty shelf priced to sell.
                if own.stock <= 0 and own.price != closed:
                    prices.append(SetPrice(store_id, closed))
                continue

            unit_cost = self._unit_cost(obs, contracts)
            free_plan = self._price_plan(obs, store_id, pools, None, unit_cost)
            demand = free_plan[1] if free_plan else 0
            our_demand += demand

            arriving = sum(c.qty for c in contracts if c.active and c.end_tick >= obs.tick + 1)
            stock_next = min(own.capacity, own.stock + arriving)
            plan = self._price_plan(obs, store_id, pools, stock_next, unit_cost) if stock_next > 0 else None
            price = plan[0] if plan else closed
            if own.price != price:
                prices.append(SetPrice(store_id, price))

            pipeline = self._pipeline(obs, contracts)
            buffer_target = self.cfg.buffer_ticks * demand
            stock_after = stock_next - (plan[1] if plan else 0)
            overflow = stock_after + pipeline - own.capacity  # units per tick that would not fit on the shelf
            excess = pipeline - demand
            too_much = excess > self.cfg.oversupply_tolerance * max(1, demand) and own.stock >= buffer_target
            if overflow > 0 or too_much:
                # Trim the smallest commitments first, never below what we expect to sell.
                floor = demand * (1.0 - self.cfg.reorder_tolerance)
                for c in sorted(contracts, key=lambda c: (c.active, c.qty, c.id)):
                    if c.end_tick < obs.tick + FIRST_DELIVERY_AFTER_TICKS or pipeline - c.qty < floor:
                        continue
                    # most of what it delivers would be thrown away
                    wasteful = overflow >= self.cfg.trim_waste_share * c.qty
                    if not (wasteful or too_much):
                        continue
                    cancels.append(CancelContract(c.id))
                    cancelled_ids.add(c.id)
                    pipeline -= c.qty
                    overflow -= c.qty
                    excess -= c.qty
                    too_much = excess > self.cfg.oversupply_tolerance * max(1, demand)
                continue

            # Build a small buffer only while the shelf is below its target; then just match sales.
            margin = self.cfg.supply_margin if own.stock < buffer_target else 0.0
            wanted = min(own.capacity, math.ceil(demand * (1.0 + margin)))
            shortfall = wanted - pipeline
            if demand > 0 and shortfall >= max(self.cfg.min_order_qty, self.cfg.reorder_tolerance * demand):
                plans.append((store_id, shortfall, demand))

        duration = self._duration(obs, sum(shortfall for _, shortfall, _ in plans), budget) if plans else None
        if duration is not None:
            share = min(1.0, our_demand / market) if market > 0 else 1.0
            held: dict[int, int] = {}  # supplier -> units per tick we already hold or have asked for
            for c in obs.contracts:
                if c.id not in cancelled_ids:
                    held[c.supplier_id] = held.get(c.supplier_id, 0) + c.qty
            for store_id, shortfall, _ in plans:
                new, spent = self._order(
                    obs, store_id, shortfall, duration, budget, claimed, held, share, market
                )
                orders.extend(new)
                budget -= spent

        return [*cancels, *prices, *orders]

    # ------------------------------------------------------------------ extension points

    def _price_plan(
        self, obs: Observation, store_id: int, pools: Sequence[int], stock: int | None, unit_cost: float
    ) -> tuple[int, int, float] | None:
        """(price, units, profit) for the coming tick with ``stock`` units on the shelf
        (``None`` = as much as customers want: the plan that supply is sized for)."""
        return best_price(
            pools,
            stock=stock,
            unit_cost=unit_cost,
            params=obs.params,
            wholesale_mean=obs.wholesale_mean,
            max_price=MAX_RETAIL_PRICE,
        )

    def _pipeline(self, obs: Observation, contracts: Sequence[ContractInfo]) -> int:
        """Units per tick that live contracts will still deliver when an order placed now starts to."""
        return sum(c.qty for c in contracts if c.end_tick >= obs.tick + FIRST_DELIVERY_AFTER_TICKS)

    def _retire(self, obs: Observation, already_cancelled: set[int]) -> list[int]:
        """Ids of healthy contracts to end ahead of time. The baseline lets every contract run out."""
        return []

    def _overhead(self, obs: Observation, duration: int) -> float:
        """Ticks paid per tick delivered: a contract of D ticks delivers D - 1 times."""
        return duration / max(1, duration - 1)

    def _unit_cost(self, obs: Observation, contracts: Sequence[ContractInfo]) -> float:
        """What a delivered unit costs us: the price we pay, spread over the ticks that deliver."""
        qty = sum(c.qty for c in contracts)
        if qty > 0:
            base = sum(c.price * c.qty for c in contracts) / qty
        elif obs.suppliers:
            base = float(min(s.price for s in obs.suppliers.values()))
        else:
            return 0.0
        return base * self._overhead(obs, obs.max_contract_duration or self.cfg.min_duration)

    def _duration(self, obs: Observation, units_per_tick: int = 0, budget: int = 0) -> int | None:
        """Contract length to request now, or ``None`` if ordering no longer makes sense.

        ``units_per_tick`` and ``budget`` describe what is about to be bought; the baseline always
        asks for the longest contract and buys fewer units if cash is short."""
        longest = obs.max_contract_duration or self.cfg.min_duration
        duration = longest
        if obs.playing_ticks is not None:
            to_end = (
                obs.playing_ticks + 1 - obs.tick
            )  # a contract ending one tick after the game wastes least
            if obs.playing_ticks_exact:
                if obs.tick + FIRST_DELIVERY_AFTER_TICKS > obs.playing_ticks:
                    return None  # nothing ordered now could arrive before the game ends
                duration = min(duration, to_end)
            else:
                # Game length is only a lower bound: keep supplying, but with short commitments near it.
                duration = min(duration, max(self.cfg.min_duration, to_end))
        duration = min(duration, longest)
        return duration if duration >= SHORTEST_DELIVERING_DURATION else None

    def _market_demand(self, obs: Observation) -> int:
        """Units per tick that all owned stores together would sell at their one-tick best price.

        Computed from public data only; used to judge which suppliers rivals will crowd into."""
        if not obs.suppliers:
            return 0
        cheapest = float(min(s.price for s in obs.suppliers.values()))
        duration = obs.max_contract_duration or self.cfg.min_duration
        unit_cost = cheapest * duration / max(1, duration - 1)
        total = 0
        for store in obs.stores.values():
            if store.owner is None:
                continue
            pools = zone_pools(obs, store.id)
            if not pools:
                continue
            plan = best_price(
                pools,
                stock=None,
                unit_cost=unit_cost,
                params=obs.params,
                wholesale_mean=obs.wholesale_mean,
                max_price=MAX_RETAIL_PRICE,
            )
            if plan:
                total += min(plan[1], store.capacity or plan[1])
        return total

    def _premium(self, obs: Observation, supplier_id: int) -> int:
        """Credits over list price at a contested supplier: ``queue_premium``, or ``evidence_premium``
        for ``evidence_memory`` ticks after one of our contracts lost that supplier's queue (E41).

        A fixed higher premium wins queues against rivals who pay +2..+7 for capacity (the round-2
        OpenAI bots) and is wasted against rivals who pay list price; our own queued contract is the
        evidence of which field we are in. 0 turns the evidence off."""
        lost = self._queue_lost.get(supplier_id)
        if self.cfg.evidence_premium > 0 and lost is not None and 0 <= obs.tick - lost <= self.cfg.evidence_memory:
            return max(self.cfg.queue_premium, self.cfg.evidence_premium)
        return self.cfg.queue_premium

    def _order(
        self,
        obs: Observation,
        store_id: int,
        qty: int,
        duration: int,
        budget: int,
        claimed: dict[int, int],
        held: dict[int, int],
        share: float,
        market: int,
    ) -> tuple[list[Action], int]:
        """Split ``qty`` units per tick over the cheapest suppliers that have room right now.

        Two guards against the rush on cheap suppliers, where a contract that does not fit waits
        in the queue with its money locked: we never hold more than our demand-proportional share
        of a supplier, and at suppliers the market is likely to fill we offer a small premium,
        which puts us ahead of every list-price request in that queue (a larger one once that
        queue has been lost, see :meth:`_premium`).
        """
        orders: list[Action] = []
        spent = 0
        left = qty
        ladder = sorted(obs.suppliers.values(), key=lambda s: (s.price, s.id))
        cheaper_capacity = 0
        for i, sup in enumerate(ladder):
            contested = cheaper_capacity < market * self.cfg.contention_factor
            cheaper_capacity += sup.capacity
            if left < self.cfg.min_order_qty:
                break
            room = sup.free - claimed.get(sup.id, 0)
            fair = math.floor(sup.capacity * share * self.cfg.fair_share_factor) - held.get(sup.id, 0)
            chunk = min(left, room, fair)
            offer = sup.price
            premium = self._premium(obs, sup.id)
            if contested and premium > 0:
                dearer = [s.price for s in ladder[i + 1 :] if s.price > sup.price]
                ceiling = min(dearer) if dearer else sup.price + premium
                offer = max(sup.price, min(sup.price + premium, ceiling))
            affordable = (budget - spent) // (offer * duration) if offer > 0 else chunk
            chunk = min(chunk, affordable)
            if chunk < self.cfg.min_order_qty:
                continue
            order = SubmitContract(sup.id, store_id, chunk, offer, duration)
            orders.append(order)
            spent += order.cost
            claimed[sup.id] = claimed.get(sup.id, 0) + chunk
            held[sup.id] = held.get(sup.id, 0) + chunk
            left -= chunk
        return orders, spent
