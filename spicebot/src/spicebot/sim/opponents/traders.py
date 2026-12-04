"""Opponents that differ in how they trade.

All eight share one plain auction policy (:class:`Trader`), so what separates them in a tournament
is what they do once they own a store: how they price, how much they stock, how long they commit
and how they treat risk. Every decision is taken from the :class:`Observation` alone and scales
with it (cash, supplier prices, reservation price, populations, shelf sizes).

The timeline all of them rely on (docs/GAME_RULES.md, sections 5 and 6). ``playing_actions`` is
called after tick ``t`` (``obs.tick == t``, with ``t == 0`` before the first tick):

  * a price set now is the price customers see on tick ``t + 1``;
  * contracts that are ACTIVE now deliver on tick ``t + 1``, before the customers arrive;
  * a contract signed now activates on tick ``t + 1`` if its supplier has room, first delivers on
    tick ``t + 2`` and makes its last delivery on its ``end_tick`` (``t + duration``).

Besides the auction, :class:`Trader` gives them the plumbing any serious team would write, so that
they lose to better strategy and not to accidents: contracts stuck in a supplier queue are moved,
suppliers are not rushed when everybody is short at once, nothing is ordered that the shelf or the
cash cannot take, the team's contract budgets are respected, and a shelf that keeps disagreeing
with the demand model corrects the quantities planned for it.
"""

from __future__ import annotations

import math
import random
from collections.abc import Sequence

from spicebot.core.model import (
    Action,
    CancelContract,
    ContractInfo,
    Observation,
    RoundInfo,
    SubmitContract,
    SupplierInfo,
)
from spicebot.rules.formulas import contract_refund, deliveries_left
from spicebot.sim.opponents.base import BaseOpponent
from spicebot.strategy.forecast import total_willing

#: Per-team contract budgets of the server (docs/GAME_RULES.md, section 6: 256 live, 5,000 in
#: total). The API does not publish them and they do not depend on the map.
LIVE_CONTRACT_LIMIT = 256
TOTAL_CONTRACT_LIMIT = 5_000


def _up(x: float) -> int:
    """Round up, ignoring binary noise: ``1.1 * 50`` is 55, not 56."""
    return math.ceil(x - 1e-9)


class Trader(BaseOpponent):
    """The auction policy and the supply bookkeeping this group has in common."""

    #: Share of its spendable cash the bot is prepared to pay for one store.
    bid_share = 0.0
    #: Cash kept out of the auction: this many ticks of a typical store's purchases, per store.
    reserve_ticks = 4.0
    #: A bid tops the visible high bid by this fraction of the bot's limit (at least one credit).
    raise_fraction = 0.02
    #: Owning nothing with at most this many rounds still to come, the limit is all spendable cash.
    last_chance_rounds = 2
    #: Share of its cash that one decision may commit to new contracts.
    cash_share = 1.0
    #: Shortest contract a bot falls back to when cash cannot pay for the length it wants.
    min_ticks = 3
    #: Supply gaps smaller than this fraction of the target are left alone (no tiny contracts).
    reorder_tolerance = 0.08
    #: A clearing price may leave at most this fraction of the shelf unsold (see clearing_price).
    shelf_slack = 0.10
    #: Step by which modelled demand is raised while a shelf keeps selling out against the model.
    hunger_step = 0.10
    #: Whether the bot corrects the quantities it plans by what its shelves actually sell (see sales).
    #: On for the bots whose price does not follow their stock; the others are corrected by the
    #: shelf itself (unsold stock lowers their price) and do better with a model that stands still.
    learns_from_shelf = False

    def __init__(self, rng: random.Random) -> None:
        super().__init__(rng)
        self._queued_since: dict[int, int] = {}  # contract id -> tick first seen waiting (stale_queued)
        self._crowded: dict[int, int] = {}  # supplier id -> last tick one of our contracts waited there
        self._signed = 0  # contracts sent so far, against the team's lifetime budget
        self._scale: dict[int, float] = {}  # store -> units a shelf really sells / units the model says
        self._promised: dict[int, tuple[int, int, int]] = {}  # store -> (tick, shelf, sales forecast)
        self._hungry: set[int] = set()  # stores proven to sell more than modelled, not yet pinned down

    # ------------------------------------------------------------------ auction

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        """Only at the final call, when rivals can no longer answer."""
        return self.final_bid(obs, rnd, self.bid_share) if final else None

    def final_bid(self, obs: Observation, rnd: RoundInfo, share: float) -> int | None:
        """Top the high bid by a small step, up to ``share`` of the cash not needed for supply."""
        if obs.auction is None or rnd.leader == obs.me or self.slots_left(obs) <= 0:
            return None
        spendable = self.spare_cash(obs, self.working_capital(obs))
        limit = share * spendable
        if self.owned(obs) == 0 and self.rounds_to_come(obs) <= self.last_chance_rounds:
            limit = float(spendable)  # ending the auction with no store is the worst outcome there is
        step = max(1, round(self.raise_fraction * limit))
        return self.legal_bid(obs, rnd, min(limit, rnd.high_bid + step))

    @staticmethod
    def buying_share(obs: Observation) -> float:
        """Share of a demand pool that buys at the one-tick profit price when a unit costs about
        the mean supplier price: ``(k - 1) / 2k`` for the game's linear demand."""
        k = obs.params.demand_elasticity_k
        return min(1.0, max(0.0, (k - 1.0) / (2.0 * k))) if k > 0 else 0.0

    def working_capital(self, obs: Observation) -> int:
        """Cash to hold back while bidding: a few ticks of purchases for the stores owned plus the
        one on offer, sized from the map's population. Never more than half the cash, so that an
        expensive map cannot keep the bot out of the auction altogether."""
        if obs.auction is None or not obs.stores:
            return 0
        ownable = min(len(obs.stores), max(1, obs.team_count) * obs.auction.max_stores_per_team)
        population = sum(z.population for z in obs.zones.values())
        units = population / max(1, ownable) * obs.params.demand_per_customer * self.buying_share(obs)
        need = self.reserve_ticks * units * obs.wholesale_mean * (self.owned(obs) + 1)
        return min(math.ceil(need), obs.balance // 2)

    def auction_phase_actions(self, obs: Observation) -> Sequence[Action]:
        """Shelves are empty until the second tick: keep every store won so far closed."""
        closed = self.closed(obs)
        return [action for sid in obs.my_store_ids for action in self.set_price(obs, sid, closed)]

    # ------------------------------------------------------------------ demand and prices

    def sales(self, obs: Observation, store_id: int, pools: Sequence[int], price: int) -> int:
        """Units the store can expect to sell at ``price`` with a full shelf: the model's demand,
        corrected by what the shelf has actually sold (for bots that learn from their shelf).

        The model is exact when the believed rule parameters are right, and the correction then
        stays at 1. When they are wrong, a shelf stocked for customers who never come would fill
        up and overflow tick after tick. Only quantities are corrected: prices always come from
        the believed model, because a correction measured at one price says little about another
        and a price that chased it would never settle."""
        return round(self._scale.get(store_id, 1.0) * self.demand(obs, pools, price))

    def _learn(self, obs: Observation, store_id: int) -> None:
        """Compare the sales of the tick just played with what :meth:`expect` recorded for it.

        Stock left on the shelf shows demand exactly: the correction is set to match it. A shelf
        that sold out shows only that demand was at least the shelf. If something had been
        expected to be left, that proves customers want more than believed; the correction then
        goes up by at least 10%, and by 10% more on every further sell-out the forecast does not
        yet account for, until a shelf with stock left pins it down. A sell-out that was expected
        says nothing more."""
        promise = self._promised.pop(store_id, None)
        own = obs.own.get(store_id)
        if promise is None or own is None or promise[0] != obs.tick - 1:
            return
        _, shelf, expected = promise
        sold = shelf - own.stock
        scale = self._scale.get(store_id, 1.0)
        if expected <= 0 or sold < 0:
            return
        if sold < shelf:
            self._hungry.discard(store_id)
            if abs(sold / expected - 1.0) > 0.02:
                scale *= sold / expected
        else:
            # A corrected forecast is rounded: a unit of expected leftover proves nothing then.
            noise = 0.0 if scale == 1.0 else 1.0 + 0.01 * shelf
            if expected < shelf - noise:
                self._hungry.add(store_id)
                scale *= max(shelf / expected, 1.0 + self.hunger_step)
            elif store_id in self._hungry and expected <= shelf:
                scale *= 1.0 + self.hunger_step  # only as far as this shelf can show, though
        self._scale[store_id] = min(4.0, max(0.1, scale))

    def expect(self, obs: Observation, store_id: int, pools: Sequence[int], shelf: int, price: int) -> int:
        """Stock expected to be left after next tick's sales at ``price``; remembers the forecast
        so that the next decision can check it against the shelf."""
        expected = self.sales(obs, store_id, pools, price)
        if shelf > 0 and self.learns_from_shelf:
            self._promised[store_id] = (obs.tick, shelf, expected)
        return shelf - min(shelf, expected)

    def demand(self, obs: Observation, pools: Sequence[int], price: int) -> int:
        """Units customers of these zone pools want at ``price`` on the next tick."""
        return total_willing(pools, price, obs.params, obs.wholesale_mean)

    def market_demand(self, obs: Observation) -> float:
        """Units per tick that all owned stores together sell at one-tick profit prices."""
        people = sum(
            zone.population
            for zone in obs.zones.values()
            if any(sid in obs.stores and obs.stores[sid].owner is not None for sid in zone.store_ids)
        )
        return people * obs.params.demand_per_customer * self.buying_share(obs)

    def blind_price(self, obs: Observation, unit_cost: float) -> int:
        """One-tick profit price of linear demand, which needs no knowledge of the store's zones."""
        return self.clamp_price((self.reservation(obs) + unit_cost) / 2.0)

    def clearing_price(self, obs: Observation, pools: Sequence[int], stock: int, floor: float) -> int:
        """Lowest price from ``floor`` up at which customers want no more than ``stock`` units.

        Demand moves in steps as the price moves by one credit. Where a step is a large part of
        the shelf (a small shelf in front of a big crowd), that price would leave much of the
        stock unsold; the price just below sells all of it and is taken instead, provided the
        shelf still serves the fulfilment target there, so that the rating does not suffer."""
        low = self.clamp_price(floor)
        if self.demand(obs, pools, low) <= stock:
            return low
        high = self.clamp_price(math.ceil(self.reservation(obs)))  # nobody buys at the reservation price
        if high <= low:
            return low
        while high - low > 1:
            middle = (low + high) // 2
            if self.demand(obs, pools, middle) <= stock:
                high = middle
            else:
                low = middle
        if self.demand(obs, pools, high) < (1.0 - self.shelf_slack) * stock:
            crowd = self.demand(obs, pools, high - 1)  # more than the shelf holds, by construction
            if stock >= obs.params.fulfillment_target * crowd:
                return high - 1
        return high

    @staticmethod
    def entry_price(unit_cost: float, profit_price: int, margin: float) -> int:
        """A thin ``margin`` over what a unit costs, never above the one-tick profit price."""
        return min(profit_price, max(math.ceil(unit_cost) + 1, round(unit_cost * (1.0 + margin))))

    def thin_price(
        self,
        obs: Observation,
        store_id: int,
        unit_cost: float,
        level: float,
        margin: float,
        memo: dict[tuple[int, float], int | None],
    ) -> int | None:
        """Price for a store that buys rating: a thin ``margin`` over ``unit_cost``, moved
        ``level`` (0..1) of the way up to the one-tick profit price. ``None`` without a demand model."""
        reference = self.profit_at(obs, store_id, unit_cost, memo)
        if reference is None:
            return None
        entry = self.entry_price(unit_cost, reference, margin)
        return round(entry + level * (reference - entry))

    # ------------------------------------------------------------------ contracts in hand

    def refund(self, obs: Observation, contract: ContractInfo, at_tick: int | None = None) -> int:
        """Cash that cancelling ``contract`` returns (its value in the score), now or at ``at_tick``."""
        return contract_refund(
            offered_price=contract.price,
            quantity_per_tick=contract.qty,
            duration_ticks=contract.duration,
            start_tick=contract.start_tick,
            end_tick=contract.end_tick,
            current_tick=obs.tick if at_tick is None else at_tick,
            penalty_percent=obs.params.contract_cancel_penalty_percent,
        )

    def review(self, obs: Observation) -> tuple[list[Action], set[int]]:
        """First step of every decision: take in what the last tick showed, then give up the
        contracts that will not deliver in time. Returns the cancellations and the ids cancelled.

        A contract still QUEUED has already missed an activation: its supplier is fuller than the
        published free capacity suggests (requests of other teams wait there too, unseen). Giving
        it up costs the cancellation penalty on the whole contract, waiting costs sales, so a
        short contract is moved at once and a long one only after waiting about a seventh of its
        length, and in both cases only if calmer suppliers have room for it. A contract about to
        expire in the queue, which would lose all of it, is always cancelled."""
        if self.learns_from_shelf:
            for store_id in obs.my_store_ids:
                self._learn(obs, store_id)
        longest = max(2, obs.max_contract_duration or 2)
        cancels: list[Action] = list(self.stale_queued(obs, longest, self._queued_since))
        dropped = {c.contract_id for c in cancels if isinstance(c, CancelContract)}
        for c in obs.contracts:
            if not c.active:
                self._crowded[c.supplier_id] = obs.tick
        room = sum(s.free for s in self.calm_suppliers(obs, strict=True))
        for c in obs.contracts:
            if c.active or c.id in dropped:
                continue
            waited = obs.tick - self._queued_since.get(c.id, obs.tick)
            if waited >= c.duration // 7 and room >= c.qty:
                cancels.append(CancelContract(c.id))
                dropped.add(c.id)
        return cancels, dropped

    def calm_suppliers(self, obs: Observation, *, strict: bool = False) -> list[SupplierInfo]:
        """Suppliers by price, without those where one of our contracts was left waiting in the
        last two ticks. Unless ``strict``, all of them when none is calm."""
        ladder = self.by_price(obs)
        calm = [s for s in ladder if obs.tick - self._crowded.get(s.id, -3) > 2]
        return calm if calm or strict else ladder

    def claims(self, obs: Observation, dropped: set[int]) -> dict[int, int]:
        """Supplier room our own waiting contracts will take when they activate."""
        claimed: dict[int, int] = {}
        for c in obs.contracts:
            if not c.active and c.id not in dropped:
                claimed[c.supplier_id] = claimed.get(c.supplier_id, 0) + c.qty
        return claimed

    def crowd_guard(self, obs: Observation, claimed: dict[int, int], need: int) -> None:
        """Leave rivals their part of every supplier's free room (by adding to ``claimed``).

        When many stores are short of supply at once, on the first tick above all, every team sees
        the same free capacity and asks for it; whoever does not fit waits in the queue with the
        money locked. Asking each supplier only for our share of the market's unmet demand keeps
        such a rush from queueing us. With nobody else short, the share is everything."""
        unmet = self.market_demand(obs) - sum(s.used for s in obs.suppliers.values())
        if need <= 0 or unmet <= need:
            return
        share = need / unmet
        for supplier in obs.suppliers.values():
            room = supplier.free - claimed.get(supplier.id, 0)
            if room > 0:
                claimed[supplier.id] = claimed.get(supplier.id, 0) + room - _up(room * share)

    def shelf_next(self, obs: Observation, store_id: int, dropped: set[int]) -> int:
        """Shelf stock when customers arrive next tick, without the contracts cancelled now."""
        own = obs.own.get(store_id)
        if own is None:
            return 0
        gone = sum(
            c.qty
            for c in obs.contracts
            if c.id in dropped and c.store_id == store_id and c.active and c.end_tick >= obs.tick + 1
        )
        return max(0, min(own.capacity, own.stock + self.arriving_next(obs, store_id) - gone))

    def price_paid(self, obs: Observation, store_id: int) -> float:
        """Average price on this store's live contracts, or the cheapest list price: what
        :meth:`unit_cost` reports, without its spread over the ticks that deliver."""
        longest = obs.max_contract_duration or 2
        return self.unit_cost(obs, store_id) * max(1, longest - 1) / longest

    @staticmethod
    def spread(price: float, duration: int) -> float:
        """Cost of a delivered unit on a contract at ``price``: paid for ``duration`` ticks, it
        delivers one time less."""
        return price * duration / max(1, duration - 1)

    def delivered_cost(self, obs: Observation, store_id: int, duration: int) -> float:
        """What a unit on the shelf costs when contracts run ``duration`` ticks. :meth:`unit_cost`
        assumes the longest contract; this spreads the same price over the length a bot buys."""
        return self.spread(self.price_paid(obs, store_id), duration)

    def quote(self, obs: Observation, qty: int, dropped: set[int]) -> float:
        """Average list price of ``qty`` units per tick bought now, cheapest calm suppliers with
        room first (the cheapest list price if nobody has room)."""
        claimed = self.claims(obs, dropped)
        left, cost = qty, 0
        for supplier in self.calm_suppliers(obs):
            take = min(left, max(0, supplier.free - claimed.get(supplier.id, 0)))
            cost += take * supplier.price
            left -= take
            if left <= 0:
                break
        return cost / (qty - left) if qty > left else float(self.cheapest_price(obs))

    def buying_price(
        self, obs: Observation, store_id: int, pools: Sequence[int], dropped: set[int], ahead: int = 2
    ) -> float:
        """Price per unit of what will be delivered ``ahead`` ticks from now: the contracts still
        running then, topped up at today's quote to a typical tick of sales.

        Supply has to be sized for the cost it will have when it arrives. Around a renewal that
        is the price of the supplier that has room now, which may be far from the price of the
        contract that is running out."""
        kept = [c for c in self.contracts_for(obs, store_id, dropped) if c.end_tick >= obs.tick + ahead]
        flow = sum(c.qty for c in kept)
        typical = self.demand(obs, pools, self.blind_price(obs, float(self.cheapest_price(obs))))
        gap = max(0, typical - flow)
        if flow + gap <= 0:
            return float(self.cheapest_price(obs))
        return (sum(c.price * c.qty for c in kept) + self.quote(obs, gap, dropped) * gap) / (flow + gap)

    def profit_at(
        self, obs: Observation, store_id: int, unit_cost: float, memo: dict[tuple[int, float], int | None]
    ) -> int | None:
        """:meth:`profit_price` without a stock limit, computed once per store and cost in a decision
        (the scan over every price is by far the most expensive step of one)."""
        key = (store_id, round(unit_cost, 6))
        if key not in memo:
            memo[key] = self.profit_price(obs, store_id, unit_cost)
        return memo[key]

    def shelf_price(
        self,
        obs: Observation,
        store_id: int,
        pools: Sequence[int],
        unit_cost: float,
        shelf: int,
        memo: dict[tuple[int, float], int | None],
    ) -> int | None:
        """:meth:`profit_price` for a shelf of ``shelf`` units. Where the shelf covers the demand
        at the unconstrained profit price, that price is the answer and the second scan is saved."""
        free = self.profit_at(obs, store_id, unit_cost, memo)
        if free is None or shelf >= self.demand(obs, pools, free):
            return free
        return self.profit_price(obs, store_id, unit_cost, stock=shelf)

    @staticmethod
    def restock_target(demand: int, carry: int, buffer: int, deliveries: int) -> int:
        """Deliveries per tick that serve ``demand`` while the stock above ``buffer`` is used up
        over the next ``deliveries`` ticks (the life of the contract about to be bought)."""
        return max(0, demand - math.ceil(max(0, carry - buffer) / max(1, deliveries)))

    # ------------------------------------------------------------------ new supply

    def thrifty(self, obs: Observation, wanted: int) -> int:
        """Stretch a short contract length just enough for the team's lifetime contract budget to
        last the game (it matters only in games of well over a thousand ticks)."""
        left = obs.ticks_left
        if not left:
            return wanted
        renewals = 3 * max(1, len(obs.my_store_ids))  # contracts one round of renewals may take
        budget = max(1, TOTAL_CONTRACT_LIMIT - self._signed)
        return max(wanted, 1 + math.ceil(1.25 * left * renewals / budget))

    def duration_for(self, obs: Observation, qty: int, budget: int, wanted: int | None = None) -> int | None:
        """The longest legal contract up to ``wanted`` that ``budget`` pays for ``qty`` units per
        tick, but not below :attr:`min_ticks`: in a long game the longest contract costs more than
        a team owns at first, so commitments start short and grow with the cash."""
        duration = self.legal_duration(obs, wanted)
        if duration is None or qty <= 0:
            return duration
        affordable = int(budget // (qty * max(1.0, obs.wholesale_mean)))
        return max(min(duration, affordable), min(duration, self.min_ticks))

    def shortfall(
        self, obs: Observation, store_id: int, want: int, carry: int, dropped: set[int], ahead: int = 2
    ) -> int:
        """Units per tick to add so that deliveries ``ahead`` ticks from now reach ``want``.

        Never more than the shelf will have room for (``carry`` is the stock expected to be left
        after the next tick's sales), and nothing when the gap is too small to bother."""
        own = obs.own[store_id]
        flow = self.pipeline(obs, store_id, ahead, dropped)
        short = min(want - flow, own.capacity - carry - flow)
        return short if short >= max(1.0, self.reorder_tolerance * want) else 0

    def surplus(
        self, obs: Observation, store_id: int, want: int, carry: int, dropped: set[int]
    ) -> list[Action]:
        """Cancellations for a store that is over-supplied (``carry`` = stock expected to be left
        after the next tick's sales).

        While deliveries would merely overflow the shelf, the smallest commitments go first and
        deliveries stay at ``want`` (or at what the shelf has room for) or above. With a whole
        tick of sales sitting unsold *and* deliveries above ``want`` by more than the cancellation
        penalty is worth (penalty / (1 - penalty): 25% at a 20% penalty), an oversized contract is
        given up even if that cuts below ``want``: the caller's top-up replaces it at the right
        size and the unsold stock bridges the two ticks until the replacement delivers."""
        own = obs.own[store_id]
        flow = self.pipeline(obs, store_id, 2, dropped)
        penalty = obs.params.contract_cancel_penalty_percent / 100.0
        ceiling = want * (1.0 + penalty / (1.0 - penalty)) if penalty < 1.0 else math.inf
        glut = flow > ceiling and carry >= want
        if carry + flow <= own.capacity and not glut:
            return []
        useful = min(want, max(0, own.capacity - carry))  # deliveries that can be shelved and sold
        out: list[Action] = []
        for c in sorted(self.contracts_for(obs, store_id, dropped), key=lambda c: (c.active, c.qty, c.id)):
            if c.end_tick < obs.tick + 2:
                continue  # it has one delivery left at most: nothing to gain
            if flow - c.qty < useful and not (glut and flow > ceiling):
                continue
            out.append(CancelContract(c.id))
            dropped.add(c.id)
            flow -= c.qty
        return out

    def trimmed_shelf(
        self, obs: Observation, store_id: int, want: int, dropped: set[int]
    ) -> tuple[int, list[Action]]:
        """Cancel surplus supply; returns the stock customers will then find next tick and the
        cancellations. The surplus is judged as if ``want`` units sell next tick."""
        shelf = self.shelf_next(obs, store_id, dropped)
        cancels = self.surplus(obs, store_id, want, max(0, shelf - want), dropped)
        return (self.shelf_next(obs, store_id, dropped) if cancels else shelf), cancels

    def no_model_price(self, obs: Observation, store_id: int, unit_cost: float, dropped: set[int]) -> int:
        """Price for a store whose demand cannot be computed (zones unknown, or nothing would
        sell at a profit): closed while the shelf is empty, the zone-free profit price otherwise."""
        if self.shelf_next(obs, store_id, dropped) <= 0:
            return self.closed(obs)
        return self.blind_price(obs, unit_cost)

    def admit(self, obs: Observation, orders: list[SubmitContract]) -> list[SubmitContract]:
        """Keep only as many new contracts as the team's contract budgets still allow."""
        room = min(LIVE_CONTRACT_LIMIT - len(obs.contracts), TOTAL_CONTRACT_LIMIT - self._signed)
        kept = orders[: max(0, room)]
        self._signed += len(kept)
        return kept

    def buy(
        self,
        obs: Observation,
        plans: Sequence[tuple[int, int]],
        duration: int | None,
        budget: int,
        dropped: set[int],
    ) -> list[SubmitContract]:
        """Contracts for ``plans`` (store id, units per tick), cheapest calm suppliers with room first."""
        if duration is None or not plans or budget <= 0:
            return []
        claimed = self.claims(obs, dropped)
        self.crowd_guard(obs, claimed, sum(qty for _, qty in plans))
        ladder = self.calm_suppliers(obs)
        orders: list[SubmitContract] = []
        for store_id, qty in plans:
            new = self.order(
                obs, store_id, qty, duration=duration, budget=budget, suppliers=ladder, claimed=claimed
            )
            budget -= sum(o.cost for o in new)
            orders.extend(new)
        return self.admit(obs, orders)

    def spend_limit(self, obs: Observation) -> int:
        return math.floor(obs.balance * self.cash_share)


class Conservative(Trader):
    """Protects its capital first. Half of the cash it starts PLAYING with is never spent; it buys
    only about half of what a store could sell, on short contracts, and asks a high price for it.

    The asking price is 75% of the reservation price, raised to the price that clears the shelf
    when the (deliberately small) stock would not cover the demand at 75%: the low volume then
    sells at the highest margin it can and no customer is turned away."""

    name = "conservative"
    description = "Keeps half its cash, stocks half of expected demand on 3-tick contracts and sells it dear."
    bid_share = 0.10
    #: Cash never falls below this share of what the bot had when PLAYING began.
    cash_floor = 0.5
    #: Share of the demand at the one-tick profit price that it keeps supplied.
    cover = 0.5
    #: Lowest selling price, as a share of the reservation price.
    price_level = 0.75
    contract_ticks = 3

    def __init__(self, rng: random.Random) -> None:
        super().__init__(rng)
        self._floor: int | None = None

    def playing_actions(self, obs: Observation) -> Sequence[Action]:
        if self._floor is None:
            self._floor = math.ceil(obs.balance * self.cash_floor)
        cancels, dropped = self.review(obs)
        prices: list[Action] = []
        plans: list[tuple[int, int]] = []
        dear = self.price_level * self.reservation(obs)
        longest = obs.max_contract_duration or 2
        duration = self.legal_duration(obs, self.thrifty(obs, self.contract_ticks))
        for sid in obs.my_store_ids:
            if sid not in obs.own:
                continue
            pools = self.pools(obs, sid)
            shelf = self.shelf_next(obs, sid, dropped)
            if shelf <= 0:
                price = self.closed(obs)
            elif pools:
                price = self.clearing_price(obs, pools, shelf, dear)
            else:
                price = self.clamp_price(dear)
            prices.extend(self.set_price(obs, sid, price))
            if not pools or duration is None:
                continue
            # Expected demand: what a store with ordinary (longest) contracts sells at its profit price.
            ordinary = self.spread(self.buying_price(obs, sid, pools, dropped), longest)
            reference = self.profit_price(obs, sid, ordinary)
            if reference is None:
                continue
            expected = self.sales(obs, sid, pools, reference)
            carry = self.expect(obs, sid, pools, shelf, price)
            want = self.restock_target(_up(self.cover * expected), carry, 0, duration - 1)
            short = self.shortfall(obs, sid, want, carry, dropped)
            if short:
                plans.append((sid, short))
        orders = self.buy(obs, plans, duration, self.spare_cash(obs, self._floor), dropped)
        return [*cancels, *prices, *orders]


class MarginMaximizer(Trader):
    """Lives in the present: every tick the price that maximises that tick's profit for the stock
    that will be on the shelf, and exactly as much supply as sells at the unconstrained profit
    price (stock left over from earlier ticks counts toward it), on the longest contracts, the
    cheapest per delivered unit.

    Rating does not enter any decision. In particular it never closes a shop: with an empty shelf
    there is no profit to maximise, so the price simply stays where it was."""

    name = "margin_maximizer"
    description = "One-tick profit price for the shelf, supply equal to the demand at it; ignores rating."
    bid_share = 0.30
    cash_share = 0.9
    learns_from_shelf = True

    def playing_actions(self, obs: Observation) -> Sequence[Action]:
        cancels, dropped = self.review(obs)
        prices: list[Action] = []
        plans: list[tuple[int, int]] = []
        memo: dict[tuple[int, float], int | None] = {}
        longest = obs.max_contract_duration or 2
        for sid in obs.my_store_ids:
            own = obs.own.get(sid)
            if own is None:
                continue
            cost = self.unit_cost(obs, sid)
            pools = self.pools(obs, sid)
            if not pools:
                if own.price is None:  # never leave a store unpriced: the server would sell at 0
                    prices.extend(self.set_price(obs, sid, self.blind_price(obs, cost)))
                continue
            # Supply is sized for what it will cost when it arrives; the price, for what is on the shelf.
            arriving_cost = self.spread(self.buying_price(obs, sid, pools, dropped), longest)
            reference = self.profit_at(obs, sid, arriving_cost, memo)
            want = self.sales(obs, sid, pools, reference) if reference is not None else 0
            shelf, cut = self.trimmed_shelf(obs, sid, want, dropped)
            cancels.extend(cut)
            best = self.shelf_price(obs, sid, pools, cost, shelf, memo) if shelf > 0 else None
            if best is not None:
                prices.extend(self.set_price(obs, sid, best))
            elif own.price is None:
                prices.extend(self.set_price(obs, sid, self.blind_price(obs, cost)))
            carry = shelf if best is None else self.expect(obs, sid, pools, shelf, best)
            want = self.restock_target(want, carry, 0, longest - 1)  # stock left over is supply too
            short = self.shortfall(obs, sid, want, carry, dropped)
            if short:
                plans.append((sid, short))
        budget = self.spend_limit(obs)
        duration = self.duration_for(obs, sum(qty for _, qty in plans), budget)
        orders = self.buy(obs, plans, duration, budget, dropped)
        return [*cancels, *prices, *orders]


class RatingBuilder(Trader):
    """Buys customers with a low price. While it builds, it sells for a thin margin over unit cost,
    far below the one-tick profit price: selling under the zone's average price raises its rating
    and lowers its rivals', and customers are shared out by rating. A small buffer on the shelf and
    a price that never promises more than the shelf holds keep fulfilment at 100%.

    It cashes in by moving the price toward the one-tick profit price: over the last fifth of the
    game when the length is known exactly, otherwise step by step once its rating is clearly above
    every rival store in its zones. A store without rivals has nobody to win customers from and
    sells at the profit price from the start."""

    name = "rating_builder"
    description = "Thin margin over cost to win rating and customers; profit price only late or once ahead."
    bid_share = 0.40
    cash_share = 0.8
    learns_from_shelf = True
    #: Margin over unit cost while building.
    thin_margin = 0.3
    #: Stock kept on the shelf after sales, in ticks of demand, and the extra supply that builds it.
    buffer_ticks = 0.5
    refill = 0.10
    #: Share of the game, at its end, used to cash in when the length is known exactly.
    last_share = 0.2
    #: Rating lead over the best rival that counts as clear, as a share of the rating range.
    clear_lead = 0.1
    #: How far the price moves toward the profit price per tick once the lead is clear.
    ratchet = 0.1

    def __init__(self, rng: random.Random) -> None:
        super().__init__(rng)
        self._cashing: dict[int, tuple[int, float]] = {}  # store -> (tick, level reached)

    def rival_ratings(self, obs: Observation, store_id: int) -> list[float]:
        """Ratings of the stores other teams own in the zones this store serves."""
        store = obs.stores.get(store_id)
        if store is None or store.zone_ids is None:
            return []
        ratings: list[float] = []
        for zone_id in store.zone_ids:
            zone = obs.zones.get(zone_id)
            for other_id in zone.store_ids if zone is not None else ():
                other = obs.stores.get(other_id)
                if other is not None and other.owner not in (None, obs.me):
                    ratings.append(other.rating)
        return ratings

    def cashing_in(self, obs: Observation, store_id: int) -> float:
        """0 = still buying rating with a thin margin, 1 = selling at the one-tick profit price."""
        rivals = self.rival_ratings(obs, store_id)
        if not rivals:
            return 1.0
        total = obs.playing_ticks
        if total is not None and obs.playing_ticks_exact:
            start = (1.0 - self.last_share) * total
            return min(1.0, max(0.0, (obs.tick + 1 - start) / max(1.0, total - start)))
        seen_at, level = self._cashing.get(store_id, (-1, 0.0))
        if seen_at == obs.tick:
            return level
        clear = self.clear_lead * (obs.params.max_rating - obs.params.min_rating)
        lead = obs.stores[store_id].rating - max(rivals)
        if lead >= clear:
            level = min(1.0, level + self.ratchet)
        elif lead < clear / 2.0:
            level = max(0.0, level - self.ratchet)
        self._cashing[store_id] = (obs.tick, level)
        return level

    def playing_actions(self, obs: Observation) -> Sequence[Action]:
        cancels, dropped = self.review(obs)
        prices: list[Action] = []
        plans: list[tuple[int, int]] = []
        memo: dict[tuple[int, float], int | None] = {}
        longest = obs.max_contract_duration or 2
        for sid in obs.my_store_ids:
            if sid not in obs.own:
                continue
            cost = self.unit_cost(obs, sid)
            pools = self.pools(obs, sid)
            level = self.cashing_in(obs, sid) if pools else 0.0
            target = self.thin_price(obs, sid, cost, level, self.thin_margin, memo) if pools else None
            if target is None or not pools:
                prices.extend(self.set_price(obs, sid, self.no_model_price(obs, sid, cost, dropped)))
                continue
            # Supply is sized for the price the units arriving two ticks from now will be sold at.
            arriving_cost = self.spread(self.buying_price(obs, sid, pools, dropped), longest)
            later = self.thin_price(obs, sid, arriving_cost, level, self.thin_margin, memo)
            demand = self.sales(obs, sid, pools, target if later is None else later)
            shelf, cut = self.trimmed_shelf(obs, sid, demand, dropped)
            cancels.extend(cut)
            price = self.clearing_price(obs, pools, shelf, target) if shelf > 0 else self.closed(obs)
            prices.extend(self.set_price(obs, sid, price))
            carry = self.expect(obs, sid, pools, shelf, price)
            buffer = _up(self.buffer_ticks * demand)
            want = self.restock_target(demand, carry, buffer, longest - 1)
            if carry < buffer:
                want += _up(self.refill * demand)
            short = self.shortfall(obs, sid, want, carry, dropped)
            if short:
                plans.append((sid, short))
        budget = self.spend_limit(obs)
        duration = self.duration_for(obs, sum(qty for _, qty in plans), budget)
        orders = self.buy(obs, plans, duration, budget, dropped)
        return [*cancels, *prices, *orders]


class SellThroughGreedy(Trader):
    """Trial and error, with no model of demand at all: it never looks at zones, populations,
    ratings or the reservation price. It starts at 1.5 times its unit cost, raises the price 5%
    after a sell-out and lowers it 5% when more than one and a half ticks of sales sit on the
    shelf (never below unit cost + 1). It orders up to 1.1 times what it sold last tick (a quarter
    of the shelf while it has no sales to go by), always from one supplier: the cheapest with room.

    What it sold is read from its own shelf: stock before + deliveries - stock after. "Up to"
    means that stock still on the shelf counts toward the 1.1: ordering 1.1 times the sales on top
    of what is left would pile up 10% more every tick and drive the price to its floor.

    Having no notion of a price nobody pays, it does not close an empty shop, and so takes the
    rating penalty of the first tick, when no store can have stock yet."""

    name = "sell_through_greedy"
    description = "No demand model: price up 5% after a sell-out, down 5% on a glut; restocks 1.1x sales."
    bid_share = 0.20
    cash_share = 0.6
    start_markup = 1.5
    step = 0.05
    #: Stock above this many ticks of the last sales is a glut.
    glut_ticks = 1.5
    growth = 1.1
    #: First order, as a share of the shelf, while there are no sales to go by.
    first_fill = 0.25

    def __init__(self, rng: random.Random) -> None:
        super().__init__(rng)
        self._price: dict[int, int] = {}
        self._book: dict[int, tuple[int, int, int]] = {}  # store -> (tick, stock, units due next tick)
        self._sold: dict[int, int] = {}  # store -> units sold on the last tick observed

    def auction_phase_actions(self, obs: Observation) -> Sequence[Action]:
        return []

    def working_capital(self, obs: Observation) -> int:
        """The shared reserve without its demand estimate: a few ticks of first orders (a quarter
        of an average shelf) for the stores owned plus the one on offer."""
        shelves = [s.capacity for s in obs.stores.values() if s.capacity]
        if obs.auction is None or not shelves:
            return 0
        fill = self.first_fill * sum(shelves) / len(shelves)
        need = self.reserve_ticks * fill * self.cheapest_price(obs) * (self.owned(obs) + 1)
        return min(math.ceil(need), obs.balance // 2)

    def observe_sales(self, obs: Observation, store_id: int) -> tuple[int | None, bool]:
        """(units sold on the tick just played, whether the shelf sold out); ``(None, False)`` when
        the previous tick was not observed."""
        own = obs.own[store_id]
        before = self._book.get(store_id)
        self._book[store_id] = (obs.tick, own.stock, self.arriving_next(obs, store_id))
        if before is None or before[0] != obs.tick - 1:
            return None, False
        _, stock, due = before
        on_shelf = stock + min(due, max(0, own.capacity - stock))
        sold = max(0, on_shelf - own.stock)
        self._sold[store_id] = sold
        return sold, on_shelf > 0 and own.stock == 0

    def playing_actions(self, obs: Observation) -> Sequence[Action]:
        cancels, dropped = self.review(obs)
        prices: list[Action] = []
        plans: list[tuple[int, int]] = []
        duration = self.legal_duration(obs, max(self.min_ticks, (obs.max_contract_duration or 0) // 4))
        for sid in obs.my_store_ids:
            own = obs.own.get(sid)
            if own is None:
                continue
            cost = self.delivered_cost(obs, sid, duration) if duration else self.unit_cost(obs, sid)
            sold, sold_out = self.observe_sales(obs, sid)
            price = self._price.get(sid)
            if price is None:
                price = round(self.start_markup * cost)
            elif sold_out:
                price = max(price + 1, round(price * (1.0 + self.step)))
            elif sold is not None and own.stock > self.glut_ticks * sold:
                price = min(price - 1, round(price * (1.0 - self.step)))
            price = self.clamp_price(max(price, _up(cost + 1.0)))
            self._price[sid] = price
            prices.extend(self.set_price(obs, sid, price))

            known = self._sold.get(sid)
            nothing_moving = known == 0 and own.stock == 0 and self.pipeline(obs, sid, 2, dropped) == 0
            if known is None or nothing_moving:
                carry, want = own.stock, _up(self.first_fill * own.capacity)
            else:
                # Order up to 1.1 x last sales: what should still be on the shelf two ticks from now,
                # if next tick sells like the last one, counts toward it.
                carry = max(0, self.shelf_next(obs, sid, dropped) - known)
                want = max(0, _up(self.growth * known) - carry)
            short = self.shortfall(obs, sid, want, carry, dropped)
            if short:
                plans.append((sid, short))

        orders: list[SubmitContract] = []
        budget = self.spend_limit(obs)
        claimed = self.claims(obs, dropped)
        for sid, short in plans if duration is not None else ():
            rooms = [(s, s.free - claimed.get(s.id, 0)) for s in self.calm_suppliers(obs)]
            # The cheapest supplier with room for all of it; failing that, the one with most room.
            source = next((s for s, room in rooms if room >= short), None) or max(
                (s for s, room in rooms if room > 0),
                key=lambda s: s.free - claimed.get(s.id, 0),
                default=None,
            )
            if source is None:
                break
            new = self.order(
                obs, sid, short, duration=duration, budget=budget, suppliers=[source], claimed=claimed
            )
            budget -= sum(o.cost for o in new)
            orders.extend(new)
        return [*cancels, *prices, *self.admit(obs, orders)]


class RiskManager(Trader):
    """Trades inside hard limits. The cancellation value locked in its live contracts never exceeds
    20% of its cash, so contracts are short and no supplier carries more than half of an order
    when another has room. Supply for a store is cancelled outright once the shelf holds more than
    two ticks of demand. If its score falls more than 5% below the score it started PLAYING with,
    it stops buying until the score has recovered (stock and running contracts keep selling).

    Within those limits it sells at the one-tick profit price for its shelf and closes an empty shop."""

    name = "risk_manager"
    description = "Locks at most 20% of cash in contracts, cuts supply on a glut, stops buying in a drawdown."
    bid_share = 0.15
    #: Cancellation value of live contracts, as a share of cash, that is never exceeded.
    exposure_cap = 0.20
    #: Stock above this many ticks of demand means supply is cancelled.
    glut_ticks = 2.0
    #: Score loss since PLAYING began that stops new orders.
    drawdown = 0.05
    contract_ticks = 4

    def __init__(self, rng: random.Random) -> None:
        super().__init__(rng)
        self._start_score: int | None = None

    def my_score(self, obs: Observation) -> int:
        for standing in obs.standings:
            if standing.team == obs.me:
                return standing.score
        stock = sum(own.stock for own in obs.own.values())
        return obs.balance + stock * self.cheapest_price(obs) + self.locked(obs, set())

    def locked(self, obs: Observation, dropped: set[int]) -> int:
        """Cancellation value of the live contracts that are being kept."""
        return sum(self.refund(obs, c) for c in obs.contracts if c.id not in dropped)

    def playing_actions(self, obs: Observation) -> Sequence[Action]:
        score = self.my_score(obs)
        if self._start_score is None:
            self._start_score = score
        halted = score < (1.0 - self.drawdown) * self._start_score
        cancels, dropped = self.review(obs)
        prices: list[Action] = []
        plans: list[tuple[int, int]] = []
        memo: dict[tuple[int, float], int | None] = {}
        duration = self.legal_duration(obs, self.thrifty(obs, self.contract_ticks))
        length = duration or self.contract_ticks
        for sid in obs.my_store_ids:
            own = obs.own.get(sid)
            if own is None:
                continue
            cost = self.delivered_cost(obs, sid, length)
            pools = self.pools(obs, sid)
            demand = 0
            if pools:  # sized for what supply will cost when it arrives
                arriving_cost = self.spread(self.buying_price(obs, sid, pools, dropped), length)
                reference = self.profit_at(obs, sid, arriving_cost, memo)
                demand = self.sales(obs, sid, pools, reference) if reference is not None else 0
            if own.stock > self.glut_ticks * demand:
                for c in self.contracts_for(obs, sid, dropped):
                    cancels.append(CancelContract(c.id))
                    dropped.add(c.id)
            shelf = self.shelf_next(obs, sid, dropped)
            best = self.shelf_price(obs, sid, pools, cost, shelf, memo) if pools and shelf > 0 else None
            price = self.no_model_price(obs, sid, cost, dropped) if best is None else best
            prices.extend(self.set_price(obs, sid, price))
            if halted or demand <= 0 or not pools:
                continue
            carry = self.expect(obs, sid, pools, shelf, price)
            if carry >= demand:
                continue  # the shelf still covers the tick a new order would first serve
            want = self.restock_target(demand, carry, 0, length - 1)
            short = self.shortfall(obs, sid, want, carry, dropped)
            if short:
                plans.append((sid, short))
        return [*cancels, *prices, *self.buy_within_cap(obs, plans, duration, dropped)]

    def buy_within_cap(
        self, obs: Observation, plans: Sequence[tuple[int, int]], duration: int | None, dropped: set[int]
    ) -> list[SubmitContract]:
        """Orders for ``plans`` that keep the locked value under the cap and spread over suppliers.

        A new contract of cost C locks ``keep * C`` (what cancelling it would return) and leaves
        ``cash - C``, so the cap holds as long as ``C <= (cap * cash - locked) / (keep + cap)``.
        Later on cash only grows and the locked value only shrinks, so it keeps holding."""
        if duration is None or not plans:
            return []
        penalty = obs.params.contract_cancel_penalty_percent
        keep = 1.0 - penalty / 100.0
        locked = self.locked(obs, dropped)
        cap = self.exposure_cap
        budget = min(obs.balance, math.floor((cap * obs.balance - locked) / (keep + cap)))
        if budget <= 0:
            return []
        total = sum(qty for _, qty in plans)
        duration = self.duration_for(obs, total, budget, duration)
        if duration is None:
            return []
        claimed = self.claims(obs, dropped)
        self.crowd_guard(obs, claimed, total)
        orders: list[SubmitContract] = []
        for sid, qty in plans:
            for part in (math.ceil(qty / 2), qty // 2):
                used = {o.supplier_id for o in orders if o.store_id == sid}
                fresh = [s for s in self.calm_suppliers(obs) if s.id not in used]
                new = self.order(
                    obs, sid, part, duration=duration, budget=budget, suppliers=fresh, claimed=claimed
                )
                if part > 0 and not new:  # no second supplier has room: concentration beats an empty shelf
                    new = self.order(obs, sid, part, duration=duration, budget=budget, claimed=claimed)
                budget -= sum(o.cost for o in new)
                orders.extend(new)

        def lock(order: SubmitContract) -> int:
            return contract_refund(
                offered_price=order.price,
                quantity_per_tick=order.qty,
                duration_ticks=order.duration,
                start_tick=None,
                end_tick=obs.tick + order.duration,
                current_tick=obs.tick,
                penalty_percent=penalty,
            )

        while orders and locked + sum(map(lock, orders)) > cap * (obs.balance - sum(o.cost for o in orders)):
            orders.pop()  # rounding in the refund formula can leave the last order a credit over
        return self.admit(obs, orders)


class EfficiencyMaximizer(Trader):
    """Squeezes the cost out of every delivered unit and throws nothing away.

    A contract of D ticks is paid for D ticks and delivers D - 1 times. On the tick before its end
    it has one delivery left but two ticks of refundable value, and 80% of two ticks is worth more
    than one delivery. So every contract is cancelled at ``end_tick - 1``, provided the shelf is
    covered without it: the replacement is ordered one tick earlier than a plain renewal would be
    (two ticks before the old contract's last delivery instead of one), goes wherever suppliers
    have free room, and is already ACTIVE when the old contract is given up. Cost per delivery
    falls from D / (D - 1) to (D - 1.6) / (D - 2) ticks' worth, with no gap in supply.

    It buys the longest contracts, never more than the shelf can take, and sets the price that
    just clears the stock that will be on the shelf."""

    name = "efficiency_maximizer"
    description = "Longest contracts, each left a tick before expiry once its replacement delivers; no waste."
    bid_share = 0.25
    cash_share = 0.9

    @staticmethod
    def swap_pays(obs: Observation) -> bool:
        """Whether two ticks of refund beat one more delivery under the believed penalty."""
        kept = 1.0 - obs.params.contract_cancel_penalty_percent / 100.0
        return 2.0 * kept > 1.0 and (obs.max_contract_duration or 0) >= 3

    @staticmethod
    def cycle_cost(obs: Observation, price: float, duration: int, swap: bool) -> float:
        """Cost of a delivered unit at ``price`` when contracts are left one tick early: paid for
        ``duration`` ticks less the refund of two, for ``duration - 2`` deliveries."""
        if not swap or duration < 3:
            return Trader.spread(price, duration)
        kept = 1.0 - obs.params.contract_cancel_penalty_percent / 100.0
        return price * (duration - 2.0 * kept) / (duration - 2)

    def retire(
        self, obs: Observation, store_id: int, demand: int, price: int, dropped: set[int]
    ) -> list[Action]:
        """Cancel contracts on the tick before their last delivery when the shelf is covered
        without them: by the stock and by the contracts already delivering beyond next tick.

        If the replacement covers the demand only in part, the refund is weighed against what the
        still needed units of that last delivery would sell for at ``price``."""
        own = obs.own[store_id]
        live = self.contracts_for(obs, store_id, dropped)
        covered = own.stock + sum(c.qty for c in live if c.active and c.end_tick >= obs.tick + 2)
        useful = min(demand, own.capacity)  # what does not fit on the shelf is not needed either
        out: list[Action] = []
        for c in sorted(live, key=lambda c: (-c.qty, c.id)):
            if not c.active or c.end_tick != obs.tick + 1:
                continue
            needed = min(c.qty, max(0, useful - covered))
            if self.refund(obs, c) > needed * price:
                out.append(CancelContract(c.id))
                dropped.add(c.id)
            else:
                covered += c.qty  # its last delivery is worth more than its refund
        return out

    def playing_actions(self, obs: Observation) -> Sequence[Action]:
        cancels, dropped = self.review(obs)
        prices: list[Action] = []
        plans: list[tuple[int, int]] = []
        swap = self.swap_pays(obs)
        ahead = 3 if swap else 2  # with the swap, a contract in its last two ticks is as good as gone
        longest = self.legal_duration(obs) or obs.max_contract_duration or 2
        for sid in obs.my_store_ids:
            if sid not in obs.own:
                continue
            cost = self.cycle_cost(obs, self.price_paid(obs, sid), longest, swap)
            pools = self.pools(obs, sid)
            reference = None
            if pools:  # sized for what supply will cost when it arrives
                arriving = self.buying_price(obs, sid, pools, dropped, ahead)
                reference = self.profit_price(obs, sid, self.cycle_cost(obs, arriving, longest, swap))
            demand = self.sales(obs, sid, pools, reference) if pools and reference is not None else 0
            if swap:
                cancels.extend(self.retire(obs, sid, demand, reference or 0, dropped))
            if reference is None or not pools:
                prices.extend(self.set_price(obs, sid, self.no_model_price(obs, sid, cost, dropped)))
                continue
            shelf, cut = self.trimmed_shelf(obs, sid, demand, dropped)
            cancels.extend(cut)
            if shelf > 0:
                price = self.clearing_price(obs, pools, shelf, math.ceil(cost) + 1)
            else:
                price = self.closed(obs)
            prices.extend(self.set_price(obs, sid, price))
            carry = self.expect(obs, sid, pools, shelf, price)
            short = self.shortfall(obs, sid, demand, carry, dropped, ahead)
            if short:
                plans.append((sid, short))
        budget = self.spend_limit(obs)
        duration = self.duration_for(obs, sum(qty for _, qty in plans), budget)
        orders = self.buy(obs, plans, duration, budget, dropped)
        return [*cancels, *prices, *orders]


class Stochastic(Trader):
    """Noise that stays inside the rules. Every tick each store gets a random price between unit
    cost and 90% of the reservation price, whatever is on the shelf; supply is topped up to a
    random 0.3 to 1.3 times the demand at the one-tick profit price, with a contract of random
    legal length from suppliers taken in random order.

    In the auction it decides per round, with equal odds, whether to bid as soon as the round opens
    or only at the final call, and bids a random 0 to 40% of its cash, once. Like the rest of the
    group it will not end the auction empty-handed if it can help it."""

    name = "stochastic"
    description = "Random but legal: random price, order size and contract length; random bids early or late."
    #: Upper end of the share of cash it bids; the share itself is drawn for every round.
    max_bid_share = 0.40
    #: Prices are drawn up to this share of the reservation price.
    price_ceiling = 0.90
    #: Supply target as a multiple of expected demand, drawn every tick.
    order_range = (0.3, 1.3)
    learns_from_shelf = True

    def __init__(self, rng: random.Random) -> None:
        super().__init__(rng)
        self._rounds: dict[int, tuple[bool, float]] = {}  # round id -> (bid when it opens?, share of cash)
        self._bid_in: set[int] = set()

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        if obs.auction is None or rnd.leader == obs.me or self.slots_left(obs) <= 0:
            return None
        if rnd.round_id not in self._rounds:
            self._rounds[rnd.round_id] = (self.rng.random() < 0.5, self.rng.uniform(0.0, self.max_bid_share))
        early, share = self._rounds[rnd.round_id]
        amount = None
        if rnd.round_id not in self._bid_in and (early or final):
            self._bid_in.add(rnd.round_id)
            amount = self.legal_bid(obs, rnd, share * obs.balance)
        if final and self.owned(obs) == 0 and self.rounds_to_come(obs) <= self.last_chance_rounds:
            rescue = self.final_bid(obs, rnd, share)
            if rescue is not None and (amount is None or rescue > amount):
                amount = rescue
        return amount

    def playing_actions(self, obs: Observation) -> Sequence[Action]:
        cancels, dropped = self.review(obs)
        prices: list[Action] = []
        orders: list[SubmitContract] = []
        budget = obs.balance
        claimed = self.claims(obs, dropped)
        ceiling = math.floor(self.price_ceiling * self.reservation(obs))
        for sid in obs.my_store_ids:
            own = obs.own.get(sid)
            if own is None:
                continue
            cost = self.unit_cost(obs, sid)
            low = self.clamp_price(math.ceil(cost))
            price = self.rng.randint(low, self.clamp_price(max(low, ceiling)))
            prices.extend(self.set_price(obs, sid, price))
            pools = self.pools(obs, sid)
            reference = self.profit_price(obs, sid, cost) if pools else None
            if reference is None or not pools:
                continue
            self.expect(obs, sid, pools, self.shelf_next(obs, sid, dropped), price)
            target = round(self.rng.uniform(*self.order_range) * self.sales(obs, sid, pools, reference))
            short = self.shortfall(obs, sid, target, own.stock, dropped)
            if not short:
                continue
            duration = self.legal_duration(obs, self.rng.randint(2, max(2, obs.max_contract_duration or 2)))
            if duration is None:
                continue
            suppliers = self.calm_suppliers(obs)
            self.rng.shuffle(suppliers)
            new = self.order(
                obs, sid, short, duration=duration, budget=budget, suppliers=suppliers, claimed=claimed
            )
            budget -= sum(o.cost for o in new)
            orders.extend(new)
        return [*cancels, *prices, *self.admit(obs, orders)]


BUILD, PROFIT, HARVEST = 0, 1, 2


class PhaseSwitcher(Trader):
    """Three strategies in a row, by thirds of the game (of its lower bound when the exact length
    is not known; with no idea of the length it stays in the middle one):

      1. *Build*: priced like :class:`RatingBuilder`, a thin margin over unit cost with a small
         buffer, to collect rating and customers.
      2. *Profit*: like :class:`MarginMaximizer`, the one-tick profit price and supply equal to
         the demand at it.
      3. *Harvest*: about 10% above the profit price. Stock is allowed to run down (supply covers
         only what the shelf will not), nothing is ordered that could not be sold before the end,
         and a contract is cancelled as soon as its refund exceeds what its remaining deliveries
         would still earn.

    Contracts are cut to end with the stage they were bought for, so each stage starts with supply
    of its own size."""

    name = "phase_switcher"
    description = "By thirds of the game: builds rating cheaply, takes one-tick profits, then harvests dear."
    bid_share = 0.30
    cash_share = 0.8
    learns_from_shelf = True
    thin_margin = RatingBuilder.thin_margin
    buffer_ticks = RatingBuilder.buffer_ticks
    refill = RatingBuilder.refill
    #: Harvest price as a multiple of the one-tick profit price.
    harvest_markup = 1.10

    @staticmethod
    def stage(obs: Observation, tick: int) -> tuple[int, int | None]:
        """Stage that ``tick`` belongs to and the last tick of that stage (``None`` = unknown)."""
        total = obs.playing_ticks
        if not total:
            return PROFIT, None
        if 3 * tick <= total:
            return BUILD, total // 3
        if 3 * tick <= 2 * total:
            return PROFIT, 2 * total // 3
        return HARVEST, total

    def unprofitable(
        self, obs: Observation, store_id: int, price: int, demand: int, dropped: set[int]
    ) -> list[Action]:
        """Contracts whose refund now beats what their remaining deliveries would still earn.

        A delivery earns ``price`` for every unit that still finds a buyer: demand not already
        served by the stock on the shelf or by contracts that end sooner. With the game length
        known exactly, deliveries after the last tick earn nothing and a contract that outlives
        the game still counts at its refund then."""
        last = obs.playing_ticks if obs.playing_ticks_exact else None
        stock = obs.own[store_id].stock
        out: list[Action] = []
        kept = 0
        for c in sorted(self.contracts_for(obs, store_id, dropped), key=lambda c: (c.end_tick, c.id)):
            final = c.end_tick if last is None else min(c.end_tick, last)
            runs = deliveries_left(start_tick=c.start_tick, end_tick=final, current_tick=obs.tick)
            span = max(1, runs if last is None else last - obs.tick)
            buyers = max(0, demand - kept - stock // span)
            worth = runs * min(c.qty, buyers) * price
            if last is not None and c.end_tick > last:
                worth += self.refund(obs, c, at_tick=last)
            if self.refund(obs, c) > worth:
                out.append(CancelContract(c.id))
                dropped.add(c.id)
            else:
                kept += c.qty
        return out

    def playing_actions(self, obs: Observation) -> Sequence[Action]:
        cancels, dropped = self.review(obs)
        prices: list[Action] = []
        plans: list[tuple[int, int]] = []
        memo: dict[tuple[int, float], int | None] = {}
        selling, _ = self.stage(obs, obs.tick + 1)  # the tick the price set now applies to
        stocking, stage_end = self.stage(obs, obs.tick + 2)  # the first tick an order placed now serves
        top = self.clamp_price(math.ceil(self.reservation(obs)) - 1)  # dearest price that still sells
        longest = obs.max_contract_duration or 2
        for sid in obs.my_store_ids:
            if sid not in obs.own:
                continue
            cost = self.unit_cost(obs, sid)
            pools = self.pools(obs, sid)
            reference = self.profit_at(obs, sid, cost, memo) if pools else None
            if reference is None or not pools:
                prices.extend(self.set_price(obs, sid, self.no_model_price(obs, sid, cost, dropped)))
                continue
            # Supply is sized for the stage it will be sold in and for what it will cost by then.
            arriving_cost = self.spread(self.buying_price(obs, sid, pools, dropped), longest)
            later = self.profit_at(obs, sid, arriving_cost, memo) or reference
            if stocking == BUILD:
                aim = self.entry_price(arriving_cost, later, self.thin_margin)
            elif stocking == PROFIT:
                aim = later
            else:
                aim = min(top, max(later, round(self.harvest_markup * later)))
            demand = self.sales(obs, sid, pools, aim)
            if selling == HARVEST:  # every delivery still to come will be sold at harvest prices
                cancels.extend(self.unprofitable(obs, sid, aim, demand, dropped))
            shelf, cut = self.trimmed_shelf(obs, sid, demand, dropped)
            cancels.extend(cut)
            if shelf <= 0:
                price = self.closed(obs)
            elif selling == BUILD:
                entry = self.entry_price(cost, reference, self.thin_margin)
                price = self.clearing_price(obs, pools, shelf, entry)
            elif selling == PROFIT:
                price = self.shelf_price(obs, sid, pools, cost, shelf, memo) or reference
            else:  # 10% above the profit price, and higher only if the shelf could not serve the demand there
                dear = min(top, max(reference, round(self.harvest_markup * reference)))
                price = self.clearing_price(obs, pools, shelf, dear)
            prices.extend(self.set_price(obs, sid, price))
            carry = self.expect(obs, sid, pools, shelf, price)
            if stocking == BUILD:
                buffer = _up(self.buffer_ticks * demand)
                want = self.restock_target(demand, carry, buffer, longest - 1)
                if carry < buffer:
                    want += _up(self.refill * demand)
            elif stocking == PROFIT:
                want = self.restock_target(demand, carry, 0, longest - 1)
            else:
                want = max(0, demand - carry)  # let the shelf run down before buying more
            short = self.shortfall(obs, sid, want, carry, dropped)
            if short:
                plans.append((sid, short))
        budget = self.spend_limit(obs)
        wanted = None
        if stage_end is not None and not (stocking == HARVEST and obs.playing_ticks_exact):
            # End with the stage; past a mere lower bound of the game length, commit as little as possible.
            wanted = max(self.min_ticks, stage_end - obs.tick + (1 if stocking == HARVEST else 0))
        duration = self.duration_for(obs, sum(qty for _, qty in plans), budget, wanted)
        orders = self.buy(obs, plans, duration, budget, dropped)
        return [*cancels, *prices, *orders]


OPPONENTS: tuple[type[BaseOpponent], ...] = (
    Conservative,
    MarginMaximizer,
    RatingBuilder,
    SellThroughGreedy,
    RiskManager,
    EfficiencyMaximizer,
    Stochastic,
    PhaseSwitcher,
)
