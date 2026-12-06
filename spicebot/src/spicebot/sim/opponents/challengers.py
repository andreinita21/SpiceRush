"""Challengers: opponents written for the team's arena (``arena/``), after the strategy was frozen.

Two of them play the plans the team weighed before SpiceBot existed, as written:

  * ``claude_plan``: robustness first; values a store by population over rivals; bids openly and
    becomes aggressive only while it has no store; prices at (reservation + cost) / 2, closes an
    empty shelf; overlapping contracts on the two cheapest suppliers; stops signing contracts that
    would run past the end (a known mistake of that plan, kept on purpose).
  * ``gemini_plan``: the "mathematical edge" plan: closed shop from the auction, exact clearing
    price, rating investment that fades towards the end and none in a monopoly, ping-pong between
    the two cheapest suppliers with +1 when they fill up, contract rolling, last-moment bids capped
    by a shelf-limited value and a two-cycle cash reserve.

The other four are strong archetypes real teams may play:

  * ``shark``: pays a lot, early, for a first good store (the behaviour that beat our protection in
    crowded markets during the held-out evaluation), then runs a tidy shop;
  * ``monopolist``: hunts zones it can own alone, including buying both stores of a two-store zone;
  * ``price_warrior``: undercuts its zone for rating and serves the extra demand;
  * ``supply_baron``: locks the cheapest suppliers with a premium and long contracts and sells the
    extra volume cheaply.

They are not part of the development set (``GROUPS``): playing them never changes the published
benchmarks. Every decision uses only the :class:`Observation`, like any other opponent.
"""

from __future__ import annotations

import math
import random
import statistics
from collections.abc import Sequence

from spicebot.api.contract import MAX_RETAIL_PRICE
from spicebot.core.model import (
    Action,
    CancelContract,
    Observation,
    RoundInfo,
    SubmitContract,
    SupplierInfo,
)
from spicebot.sim.opponents.base import BaseOpponent
from spicebot.strategy.forecast import best_price, peak_profit_per_customer, total_willing, zone_pools

#: Contract budgets of the server (docs/GAME_RULES.md, section 6).
LIVE_CONTRACT_LIMIT = 256
TOTAL_CONTRACT_LIMIT = 5_000


class _Challenger(BaseOpponent):
    """Shared plumbing: store valuation, a configurable auction policy, exact pricing, supply that
    tracks expected sales, contract rolling, queue hygiene. Subclasses change the knobs and override
    the hooks that make them different."""

    # --- auction
    assumed_ticks = 120          # game length used for valuation until the real one is known
    value_share = 0.35           # never bid more than this share of a store's estimated value
    cash_share_first = 0.45      # cap as a share of spendable cash, first store
    cash_share_next = 0.25       # ... further stores
    reserve_share = 0.15         # cash kept back from bidding
    snipe = True                 # bid only at the final call (rivals cannot answer)
    min_quality = 0.75           # skip stores below this share of the best one still to come
    dnq_rounds = 3               # with no store and this few rounds left, bid to win
    dnq_share = 0.85             # ... up to this share of cash
    closing_markup = 1.1         # at the final call, aim this far above recent closing prices
    # --- operations
    roll = True                  # replace contracts two ticks before their end, cancel one tick before
    premium = 1                  # credits over list price at contested suppliers
    contested_util = 0.7         # a supplier counts as contested above this utilisation
    buffer = 1.05                # order this multiple of expected sales
    price_factor = 1.0           # multiplier on the profit price when rivals share a zone
    min_margin = 0.08            # never price below unit cost x (1 + this)
    patience = 2                 # cancel a contract stuck in a queue after this many ticks
    max_cash_share = 0.7         # share of cash one tick's new contracts may commit
    min_duration = 3             # duration 1 never delivers, 2 pays double per unit
    supplier_limit: int | None = None  # use only the N cheapest suppliers (None = all)

    def __init__(self, rng: random.Random) -> None:
        super().__init__(rng)
        self._queued_since: dict[int, int] = {}
        self._submitted = 0
        self._tick_prices: dict[int, int] = {}

    # ================================================================== valuation

    def _store_zones(self, obs: Observation, store_id: int | None, zone_names: Sequence[str]) -> list[int]:
        if store_id is not None and store_id in obs.stores and obs.stores[store_id].zone_ids is not None:
            return list(obs.stores[store_id].zone_ids or ())
        by_name = {z.name: z.id for z in obs.zones.values()}
        return [by_name[n] for n in zone_names if n in by_name]

    def _sale_chance(self, obs: Observation) -> float:
        """Chance an unsold store still to be auctioned ends up with an owner."""
        to_come = max(1, len(obs.stores) - len(obs.auctioned_store_ids))
        return min(1.0, (self.rival_open_slots(obs) + self.slots_left(obs)) / to_come)

    def _expected_rivals(self, obs: Observation, zone_id: int, store_id: int | None) -> float:
        zone = obs.zones.get(zone_id)
        if zone is None:
            return 0.0
        chance = self._sale_chance(obs)
        rivals = 0.0
        for sid in zone.store_ids:
            if sid == store_id or sid not in obs.stores:
                continue
            owner = obs.stores[sid].owner
            if owner is not None:
                rivals += 1.0
            elif sid not in obs.auctioned_store_ids:
                rivals += chance
        return rivals

    def _customers(self, obs: Observation, store_id: int | None, zone_names: Sequence[str]) -> float:
        total = 0.0
        for zid in self._store_zones(obs, store_id, zone_names):
            zone = obs.zones.get(zid)
            if zone is not None:
                total += zone.population / (1.0 + self._expected_rivals(obs, zid, store_id))
        return total

    def _cost_guess(self, obs: Observation) -> float:
        d = obs.max_contract_duration or 5
        base = float(self.cheapest_price(obs))
        if d <= 2:
            return base * 2
        overhead = (d - 1.6) / (d - 2) if self.roll and d >= 3 else d / (d - 1)
        return base * overhead

    def _game_length(self, obs: Observation) -> int:
        return obs.playing_ticks or self.assumed_ticks

    def _value(self, obs: Observation, store_id: int | None, zone_names: Sequence[str], capacity: int | None) -> float:
        customers = self._customers(obs, store_id, zone_names)
        per_customer = peak_profit_per_customer(obs.params, obs.wholesale_mean, self._cost_guess(obs))
        units_cap = None
        if capacity:
            # A shelf caps sales per tick at its capacity (deliveries refill it every tick).
            units_cap = capacity
        demand_units = customers * obs.params.demand_per_customer * 0.5
        scale = 1.0 if units_cap is None or demand_units <= units_cap else units_cap / demand_units
        return customers * per_customer * scale * self._game_length(obs) * self._value_multiplier(obs, store_id, zone_names)

    def _value_multiplier(self, obs: Observation, store_id: int | None, zone_names: Sequence[str]) -> float:
        return 1.0

    def _best_to_come(self, obs: Observation) -> float:
        best = 0.0
        for sid, store in obs.stores.items():
            if sid in obs.auctioned_store_ids or store.owner is not None:
                continue
            best = max(best, self._value(obs, sid, (), store.capacity))
        for rnd in obs.open_rounds:
            best = max(best, self._value(obs, rnd.store_id, rnd.zone_names, rnd.capacity))
        return best

    # ================================================================== auction

    def _rounds_left(self, obs: Observation) -> int:
        return max(0, len(obs.stores) - obs.rounds_closed)

    def _urgent(self, obs: Observation) -> bool:
        if self.owned(obs) > 0:
            return False
        rounds = self._rounds_left(obs)
        storeless_rivals = sum(
            1
            for s in obs.standings
            if s.team != obs.me and not any(st.owner == s.team for st in obs.stores.values())
        )
        return rounds <= self.dnq_rounds or rounds <= storeless_rivals + 1

    def _limit(self, obs: Observation, rnd: RoundInfo) -> int:
        spendable = obs.balance * (1.0 - self.reserve_share)
        share = self.cash_share_first if self.owned(obs) == 0 else self.cash_share_next
        value = self._value(obs, rnd.store_id, rnd.zone_names, rnd.capacity)
        limit = min(share * spendable, self.value_share * value)
        if self._urgent(obs):
            limit = max(limit, self.dnq_share * obs.balance)
        return int(limit)

    def _worth_it(self, obs: Observation, rnd: RoundInfo) -> bool:
        if self._urgent(obs):
            return True
        to_come = self._rounds_left(obs)
        if to_come <= max(1, self.slots_left(obs)) * 1.3:
            return True
        best = self._best_to_come(obs)
        if best <= 0:
            return True
        return self._value(obs, rnd.store_id, rnd.zone_names, rnd.capacity) >= self.min_quality * best

    def _recent_closing(self, obs: Observation) -> float:
        recent = [b for b in obs.closing_bids[-5:] if b > 0]
        return statistics.median(recent) if recent else 0.0

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        if self.slots_left(obs) <= 0 or rnd.leader == obs.me:
            return None
        if self.snipe and not final:
            return None
        if not self._worth_it(obs, rnd):
            return None
        limit = self._limit(obs, rnd)
        step = max(1, int(0.03 * limit))
        amount = rnd.high_bid + step
        if final:
            amount = max(amount, int(self.closing_markup * self._recent_closing(obs)))
        amount = min(amount, limit)
        return self.legal_bid(obs, rnd, amount)

    def auction_phase_actions(self, obs: Observation) -> Sequence[Action]:
        out: list[Action] = []
        for sid in obs.my_store_ids:
            own = obs.own.get(sid)
            if own is not None and own.stock <= 0:
                out += self.set_price(obs, sid, self.closed(obs))
        return out

    # ================================================================== playing

    def _rivals_in_zones(self, obs: Observation, store_id: int) -> bool:
        store = obs.stores.get(store_id)
        if store is None or not store.zone_ids:
            return False
        for zid in store.zone_ids:
            zone = obs.zones.get(zid)
            if zone is None:
                continue
            for sid in zone.store_ids:
                other = obs.stores.get(sid)
                if sid != store_id and other is not None and other.owner not in (None, obs.me):
                    return True
        return False

    def _pricing_factor(self, obs: Observation, store_id: int) -> float:
        return self.price_factor if self._rivals_in_zones(obs, store_id) else 1.0

    def _free_price(self, obs: Observation, store_id: int, cost: float) -> int | None:
        pools = zone_pools(obs, store_id)
        if not pools:
            return None
        plan = best_price(pools, stock=None, unit_cost=cost, params=obs.params,
                          wholesale_mean=obs.wholesale_mean, max_price=MAX_RETAIL_PRICE)
        return None if plan is None else plan[0]

    def _sell_out_price(self, obs: Observation, store_id: int, stock: int) -> int:
        """Lowest price at which willing demand does not exceed ``stock``."""
        pools = zone_pools(obs, store_id) or []
        lo, hi = 1, max(1, math.ceil(self.reservation(obs)) + 1)
        while lo < hi:
            mid = (lo + hi) // 2
            if total_willing(pools, mid, obs.params, obs.wholesale_mean) <= stock:
                hi = mid
            else:
                lo = mid + 1
        return lo

    def _price(self, obs: Observation, store_id: int, stock: int, cost: float) -> int:
        if stock <= 0:
            return self.closed(obs)
        pools = zone_pools(obs, store_id)
        if not pools:
            return self.closed(obs)
        free = self._free_price(obs, store_id, cost)
        if free is None:
            return self.closed(obs)
        price = free * self._pricing_factor(obs, store_id)
        # Never sell the same goods cheaper than the price that empties the shelf exactly: below it
        # demand goes unserved and the rating falls (the guard SpiceBot also uses).
        price = max(price, self._sell_out_price(obs, store_id, stock))
        price = max(price, math.ceil(cost * (1.0 + self.min_margin)))
        return self.clamp_price(price)

    def _target_units(self, obs: Observation, store_id: int, cost: float) -> int:
        own = obs.own.get(store_id)
        free = self._free_price(obs, store_id, cost)
        if own is None or free is None:
            return 0
        price = max(math.ceil(cost * (1.0 + self.min_margin)), round(free * self._pricing_factor(obs, store_id)))
        units = self.willing(obs, store_id, price)
        return min(own.capacity, math.ceil(units * self.buffer))

    def _suppliers(self, obs: Observation) -> list[SupplierInfo]:
        ranked = self.by_price(obs)
        return ranked[: self.supplier_limit] if self.supplier_limit else ranked

    def _offer(self, obs: Observation, sup: SupplierInfo, ranked: Sequence[SupplierInfo]) -> int:
        util = sup.used / sup.capacity if sup.capacity else 1.0
        if util < self.contested_util or self.premium <= 0:
            return sup.price
        dearer = [s.price for s in ranked if s.price > sup.price]
        cap = (min(dearer) - 1) if dearer else sup.price + self.premium
        return max(sup.price, min(sup.price + self.premium, cap))

    def _duration(self, obs: Observation, qty: int, budget: int) -> int | None:
        longest = self.legal_duration(obs)
        if longest is None:
            return None
        if obs.playing_ticks is not None and obs.ticks_left is not None and obs.ticks_left <= 1:
            return None
        cheapest = max(1, self.cheapest_price(obs))
        # In short games the server's limit can be 2 (10% of 25 ticks): one delivery for two paid
        # ticks. Still worth it while customers pay more than twice the supplier price.
        shortest = self.min_duration
        if longest < shortest and longest >= 2 and self.reservation(obs) > 2.2 * cheapest:
            shortest = longest
        for d in range(longest, shortest - 1, -1):
            if qty * cheapest * d <= budget:
                return d
        return longest if longest >= shortest else None

    def _rolling_pays(self, duration: int) -> bool:
        if duration < 3:
            return False
        penalty = 0.2  # believed; the API does not publish it
        return penalty < (duration - 2) / (2 * (duration - 1))

    def _retiring_next(self, obs: Observation) -> set[int]:
        """Contracts to be cancelled next tick, which a new order has to replace now."""
        if not self.roll:
            return set()
        return {c.id for c in obs.contracts if c.active and c.end_tick == obs.tick + 2 and self._rolling_pays(c.duration)}

    def _retire_now(self, obs: Observation, skip: set[int]) -> list[CancelContract]:
        if not self.roll:
            return []
        out = []
        for c in obs.contracts:
            if c.id in skip or not c.active or c.end_tick != obs.tick + 1 or not self._rolling_pays(c.duration):
                continue
            replaced = any(
                o.id != c.id and o.store_id == c.store_id and o.active and o.end_tick >= obs.tick + 2
                for o in obs.contracts
            )
            if replaced:
                out.append(CancelContract(c.id))
        return out

    def _allow_new_orders(self, obs: Observation) -> bool:
        return (
            len(obs.contracts) < LIVE_CONTRACT_LIMIT - 8
            and self._submitted < TOTAL_CONTRACT_LIMIT * 0.8
        )

    def _orders_for(
        self, obs: Observation, store_id: int, need: int, duration: int, budget: int, claimed: dict[int, int]
    ) -> list[SubmitContract]:
        ranked = self.by_price(obs)
        out: list[SubmitContract] = []
        left, spent = need, 0
        for sup in self._suppliers(obs):
            if left <= 0:
                break
            offer = self._offer(obs, sup, ranked)
            room = sup.free - claimed.get(sup.id, 0)
            affordable = (budget - spent) // (offer * duration) if offer > 0 else left
            chunk = min(left, room, sup.capacity, affordable)
            if chunk < 1:
                continue
            o = SubmitContract(sup.id, store_id, chunk, offer, duration)
            out.append(o)
            spent += o.cost
            claimed[sup.id] = claimed.get(sup.id, 0) + chunk
            left -= chunk
        return out

    def _arriving(self, obs: Observation, store_id: int, cancelled: set[int]) -> int:
        return sum(
            c.qty for c in obs.contracts
            if c.store_id == store_id and c.active and c.end_tick >= obs.tick + 1 and c.id not in cancelled
        )

    def playing_actions(self, obs: Observation) -> Sequence[Action]:
        acts: list[Action] = list(self.stale_queued(obs, self.patience, self._queued_since))
        cancelled = {a.contract_id for a in acts if isinstance(a, CancelContract)}
        retire = self._retire_now(obs, cancelled)
        acts += retire
        cancelled |= {a.contract_id for a in retire}
        retiring_next = self._retiring_next(obs)
        budget = int(self.spare_cash(obs) * self.max_cash_share)
        claimed: dict[int, int] = {}
        for sid in obs.my_store_ids:
            own = obs.own.get(sid)
            if own is None:
                continue
            cost = self.unit_cost(obs, sid)
            stock_next = min(own.capacity, own.stock + self._arriving(obs, sid, cancelled))
            price = self._price(obs, sid, stock_next, cost)
            acts += self.set_price(obs, sid, price)
            if not self._allow_new_orders(obs):
                continue
            target = self._target_units(obs, sid, cost)
            have = self.pipeline(obs, sid, ahead=2, exclude=cancelled | retiring_next)
            surplus = max(0, own.stock - target)
            need = target - have - surplus
            # Deliveries two ticks from now land on what the next tick leaves unsold: never order
            # more than that shelf can take (overflow is thrown away, already paid for).
            left_after = max(0, stock_next - min(stock_next, self.willing(obs, sid, price)))
            need = min(need, own.capacity - left_after - have)
            if need < max(1, math.ceil(0.05 * target)):
                continue
            duration = self._duration(obs, need, budget)
            if duration is None:
                continue
            orders = self._orders_for(obs, sid, need, duration, budget, claimed)
            budget -= sum(o.cost for o in orders)
            self._submitted += len(orders)
            acts += orders
        return acts


# ====================================================================== the two plans


class ClaudePlan(_Challenger):
    """The plan the team got from Claude (Opus 5.5), seven steps, played as written."""

    name = "claude_plan"
    description = "Claude's plan as written: open bids, aggressive only without a store, (R+c)/2 pricing, two cheapest suppliers, stops contracts before the end"

    snipe = False
    value_share = 0.5
    cash_share_first = 0.4
    cash_share_next = 0.25
    reserve_share = 0.2
    min_quality = 0.6
    dnq_share = 0.7
    roll = False                 # the plan never sells back a contract's last delivery
    premium = 0                  # it raises an offer only after a contract got stuck
    supplier_limit = 2           # "overlapping contracts on the cheap suppliers (18-19)"
    price_factor = 0.97          # "slightly below the zone average"

    def __init__(self, rng: random.Random) -> None:
        super().__init__(rng)
        self._stuck_bonus = 0

    def _price(self, obs: Observation, store_id: int, stock: int, cost: float) -> int:
        own = obs.own.get(store_id)
        if stock <= 0 or own is None:
            return self.closed(obs)
        reserve = self.reservation(obs)
        price = (reserve + cost) / 2.0 * self._pricing_factor(obs, store_id)
        if own.stock > 0.8 * own.capacity:  # stock valve
            price *= 0.95
        left = obs.ticks_left
        if left is not None and left <= 2:  # endgame: empty the shelf at any price above the stock value
            price = max(self.cheapest_price(obs) + 1, self._sell_out_price(obs, store_id, stock))
        return self.clamp_price(max(price, cost * 1.02))

    def _duration(self, obs: Observation, qty: int, budget: int) -> int | None:
        d = super()._duration(obs, qty, budget)
        left = obs.ticks_left
        if d is None or left is None:
            return d
        # "Stop signing contracts that run past the final tick."
        fit = min(d, left)
        return fit if fit >= min(self.min_duration, d) else None

    def _offer(self, obs: Observation, sup: SupplierInfo, ranked: Sequence[SupplierInfo]) -> int:
        return sup.price + self._stuck_bonus

    def playing_actions(self, obs: Observation) -> Sequence[Action]:
        stuck = any(not c.active and obs.tick - self._queued_since.get(c.id, obs.tick) >= self.patience
                    for c in obs.contracts)
        if stuck:
            self._stuck_bonus = min(self._stuck_bonus + 1, 3)  # micro-raise after a stuck contract
        return super().playing_actions(obs)


class GeminiPlan(_Challenger):
    """The plan the team got from Gemini: six modules on top of Claude's robustness."""

    name = "gemini_plan"
    description = "Gemini's plan: closed shop from the auction, exact clearing price, fading rating investment, ping-pong suppliers +1, rolling, shelf-capped sniping"

    snipe = True
    value_share = 0.4
    cash_share_first = 0.45
    cash_share_next = 0.3
    min_quality = 0.8
    premium = 1
    contested_util = 0.7
    supplier_limit = 2           # ping-pong between the two cheapest suppliers

    def _reserve(self, obs: Observation) -> float:
        # "CashReserve(2 cycles)": two contract cycles of a typical store at the cheapest price.
        d = obs.max_contract_duration or 5
        typical = max((z.population for z in obs.zones.values()), default=0) * obs.params.demand_per_customer * 0.4
        return 2 * d * typical * self.cheapest_price(obs)

    def _limit(self, obs: Observation, rnd: RoundInfo) -> int:
        base = super()._limit(obs, rnd)
        if self._urgent(obs):
            return base
        return int(max(0, min(base, obs.balance - self._reserve(obs))))

    def _pricing_factor(self, obs: Observation, store_id: int) -> float:
        if not self._rivals_in_zones(obs, store_id):
            return 1.0  # monopoly: never undercut, the price signal is zero anyway
        length = self._game_length(obs)
        left = obs.ticks_left if obs.ticks_left is not None else max(0, length - obs.tick)
        return 1.0 - 0.10 * min(1.0, left / max(1, length))  # lambda(t) fades to zero at the end

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        # ZONE_PARALLEL hedge: with several rounds open and no store, an early modest bid on a second one.
        if not final and self.owned(obs) == 0 and len(obs.open_rounds) > 1 and self.slots_left(obs) > 0:
            ranked = sorted(obs.open_rounds, key=lambda r: -self._value(obs, r.store_id, r.zone_names, r.capacity))
            if len(ranked) > 1 and rnd.round_id == ranked[1].round_id and rnd.leader is None:
                return self.legal_bid(obs, rnd, min(self._limit(obs, rnd) * 0.3, rnd.high_bid + 1 + self._recent_closing(obs) * 0.5))
        return super().auction_bid(obs, rnd, final=final)


# ====================================================================== archetypes


class Shark(_Challenger):
    """Pays a lot, early, for a first good store; then a tidy, rolling shop."""

    name = "shark"
    description = "Jump-bids up to 80% of its cash early for a first good store, 30% for a second; tidy rolling shop with exact prices"

    snipe = False
    value_share = 10.0           # cash, not value, is its limit
    cash_share_first = 0.8 / 0.95
    cash_share_next = 0.3
    reserve_share = 0.05
    min_quality = 0.8

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        if self.slots_left(obs) <= 0 or rnd.leader == obs.me or not self._worth_it(obs, rnd):
            return None
        limit = self._limit(obs, rnd)
        if self.owned(obs) == 0:
            # A jump bid that tells everybody this store is taken.
            amount = max(rnd.high_bid + max(1, int(0.05 * limit)), int(0.5 * limit))
        else:
            amount = rnd.high_bid + max(1, int(0.05 * limit))
        return self.legal_bid(obs, rnd, min(amount, limit))


class Monopolist(_Challenger):
    """Hunts zones it can own alone and pays up for them."""

    name = "monopolist"
    description = "Values a store by the monopoly it can give (sole owner, or both stores of a two-store zone) and pays up to 2.5x for it; never undercuts"

    value_share = 0.45
    cash_share_first = 0.5
    cash_share_next = 0.45
    min_quality = 0.7
    price_factor = 1.0

    def _value_multiplier(self, obs: Observation, store_id: int | None, zone_names: Sequence[str]) -> float:
        best = 1.0
        for zid in self._store_zones(obs, store_id, zone_names):
            zone = obs.zones.get(zid)
            if zone is None:
                continue
            others = [sid for sid in zone.store_ids if sid != store_id and sid in obs.stores]
            rival_owned = any(obs.stores[s].owner not in (None, obs.me) for s in others)
            if rival_owned:
                continue
            mine = any(obs.stores[s].owner == obs.me for s in others)
            open_left = [s for s in others if obs.stores[s].owner is None and s not in obs.auctioned_store_ids]
            if mine and not open_left:
                best = max(best, 2.5)       # completes a monopoly
            elif not open_left:
                best = max(best, 2.0)       # nobody can join any more
            elif len(others) <= 1:
                best = max(best, 1.6)       # a two-store zone: one more store and it is ours
        return best


class PriceWarrior(_Challenger):
    """Undercuts its zone for rating and serves the extra demand."""

    name = "price_warrior"
    description = "Prices 15% below its profit price wherever it has rivals to win rating and customers, stocks for the extra demand, never below cost + 10%"

    price_factor = 0.85
    buffer = 1.12
    min_margin = 0.10
    value_share = 0.35


class SupplyBaron(_Challenger):
    """Locks the cheapest suppliers and floods its shelves."""

    name = "supply_baron"
    description = "Buys the cheapest suppliers' capacity at +2 with long contracts, stocks for a 20% lower price and sells the volume, crowding rivals into dearer suppliers"

    premium = 2
    contested_util = 0.0        # always pays the premium: first in every queue
    buffer = 1.12
    price_factor = 0.9
    max_cash_share = 0.85
    supplier_limit = 3

    def _target_units(self, obs: Observation, store_id: int, cost: float) -> int:
        own = obs.own.get(store_id)
        free = self._free_price(obs, store_id, cost)
        if own is None or free is None:
            return 0
        units = self.willing(obs, store_id, max(math.ceil(cost * 1.08), round(free * 0.8)))
        return min(own.capacity, math.ceil(units * self.buffer))


class GeminiCarbon(BaseOpponent):
    """500-tick master strategy (`gemini-carbon`) exposed as an Arena challenger."""

    name = "gemini-carbon"
    description = (
        "Long-horizon 500-tick strategy over enhanced_v2: shelf-aware credit ceiling, locked-zone bonus, "
        "deterministic tie-break, slot-safe ZONE_PARALLEL FALLBACK seeds, zone-stats rival tomography, "
        "uncapped post-tick-1 cheap spice, unpressured list-price ordering, and T-1 cancellation arbitrage"
    )

    def __init__(self, rng: random.Random) -> None:
        super().__init__(rng)
        from pathlib import Path
        from spicebot.config import load_settings
        from spicebot.strategy.gemini_carbon import GeminiCarbonAgent, GeminiCarbonConfig

        cfg_dir = Path(__file__).resolve().parents[4] / "config"
        settings = load_settings("simulation", config_dir=cfg_dir, require_server=False)
        self._agent = GeminiCarbonAgent(GeminiCarbonConfig.from_strategy(settings.strategy))

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        return self._agent.auction_bid(obs, rnd, final=final)

    def actions(self, obs: Observation) -> list[Action]:
        return list(self._agent.actions(obs))


OPPONENTS: tuple[type[BaseOpponent], ...] = (
    GeminiCarbon,
    ClaudePlan,
    GeminiPlan,
    Shark,
    Monopolist,
    PriceWarrior,
    SupplyBaron,
)

