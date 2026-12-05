"""OpenAI plans: opponents that play, as written, the bots OpenAI models proposed for this contest.

On 5 December 2026 the same brief (``experiments/prompts/O1.txt``: the exact rules, ~20 teams,
~500 ticks, "design the strongest bot, then two aggressive alternatives that beat a careful
last-moment sniper with 60% caps and a tight shop") was given to OpenAI models through the team's
ChatGPT account: GPT-6.2 and GPT-6 (ChatGPT, thinking effort High) and ``gpt-6-astra`` and
``gpt-6.1-sol`` (Codex CLI). Their full answers are in ``experiments/results/O1_answers/``; each
class below names the answer it plays and keeps its numbers.

Nothing here is SpiceBot: these are arena opponents (group ``openai_plans``), never part of the
development set, and every decision uses only the :class:`Observation`, like any other opponent.
Where a plan relies on something an observation does not carry (the sales-weighted zone average
price, rivals' hidden bids), it is estimated the way the plan itself says: the zone average from
our own rating change (``rating = b + (avg - p) / avg x 0.05``), rivals from public cash.
"""

from __future__ import annotations

import math
import random
from collections.abc import Sequence

from spicebot.core.model import (
    Action,
    Observation,
    RoundInfo,
    SubmitContract,
    SupplierInfo,
)
from spicebot.sim.opponents.base import BaseOpponent
from spicebot.sim.opponents.challengers import _Challenger


class _OpenAIPlan(_Challenger):
    """Shared plumbing of the OpenAI plans, on top of the arena's challenger plumbing.

    Adds what the plans have in common and the challengers lack: a zone-average estimate from our
    own rating, a price ceiling tied to that average and to our rating, staged anti-DNQ caps, an
    economic cap on the bid (share of the store's value), a working-capital reserve kept out of the
    auction, a startup then a steady contract length, supplier chunks no larger than a share of the
    supplier's capacity, a limit on simultaneous leads in parallel auctions, and an endgame that
    drops the rating play and fits contracts to the ticks left (live contracts already count in net
    worth at their cancellation value, so the plans' 'compare keeping with cancelling' needs no action)."""

    # --- auction (shares of current cash unless named otherwise)
    assumed_ticks = 500              # the brief: about 500 playing ticks
    reserve_ticks = 12               # working capital kept out of the auction: this many ticks of supply
    reserve_floor = 2_000            # ... plus this much cash
    early_share = 0.0                # an early bid of this share of cash (0 = none)
    snipe_step = 0.0                 # final bid: visible best + max(1, this x cap)
    max_leads = 2                    # parallel auctions: rounds we may lead at once
    #: anti-DNQ stages: (remaining stores <= factor x storeless teams + extra, cap share of cash)
    dnq_stages: tuple[tuple[float, int, float], ...] = ((1.5, 0, 0.75), (1.0, 0, 0.9))
    #: (share of all lots still to come, cap share of cash): a plan's "at most 20% of lots remain"
    dnq_lots: tuple[float, float] | None = None
    # --- pricing
    rating_ceiling = True            # cap the price at m(rating) x estimated zone average
    #: (rating below, multiplier on the estimated zone average)
    ceiling_table: tuple[tuple[float, float], ...] = ((2.5, 0.96), (4.3, 1.06), (9.9, 1.08))
    ceiling_haircut = 0.01           # extra cut while the estimate has few samples
    avg_smoothing = 0.25             # weight of a new zone-average sample
    supply_overrides = True          # stock that cannot meet demand raises the price
    rating_off_ticks = 25            # drop the rating ceiling this many ticks before the end
    # --- supply
    startup_duration = 12            # first contracts
    steady_duration = 32             # then
    chunk_share = 0.25               # never ask a supplier for more than this share of its capacity
    premium_cap_pct = 0.08           # premium ceiling over list price
    stock_ticks = 2.0                # target stock on the shelf, in ticks of sales
    stock_cap_share = 0.35           # ... capped at this share of shelf capacity
    taper_from = 50                  # endgame: taper the stock target from here ...
    taper_to = 5                     # ... to zero here
    cost_floor_add = 1.0             # never price below effective unit cost + this

    def __init__(self, rng: random.Random) -> None:
        super().__init__(rng)
        self._avg: dict[int, float] = {}
        self._avg_n: dict[int, int] = {}
        self._prev: dict[int, tuple[int, float, int]] = {}  # store -> (price, rating, tick)

    # ================================================================== auction

    def _reserve(self, obs: Observation, rnd: RoundInfo | None = None) -> float:
        """Working capital the plan keeps out of the auction: ``reserve_ticks`` of the supply the
        store on offer (or the largest zone) would need, plus ``reserve_floor``."""
        if rnd is not None:
            customers = self._customers(obs, rnd.store_id, rnd.zone_names)
        else:
            customers = max((z.population for z in obs.zones.values()), default=0)
        units = customers * obs.params.demand_per_customer * 0.4
        return self.reserve_ticks * units * max(1, self.cheapest_price(obs)) + self.reserve_floor

    def _storeless_rivals(self, obs: Observation) -> int:
        owners = {st.owner for st in obs.stores.values() if st.owner}
        return sum(1 for s in obs.standings if s.team != obs.me and s.team not in owners)

    def _dnq_cap(self, obs: Observation) -> float | None:
        """Share of cash allowed by the anti-DNQ stage we are in, or ``None`` outside them."""
        if self.owned(obs) > 0:
            return None
        rounds = self._rounds_left(obs)
        storeless = self._storeless_rivals(obs) + 1
        cap = None
        for factor, extra, share in self.dnq_stages:
            if rounds <= factor * storeless + extra:
                cap = share if cap is None else max(cap, share)
        if self.dnq_lots is not None and rounds <= self.dnq_lots[0] * max(1, len(obs.stores)):
            cap = self.dnq_lots[1] if cap is None else max(cap, self.dnq_lots[1])
        if rounds <= 1:
            cap = 1.0
        return cap

    def _urgent(self, obs: Observation) -> bool:
        return self._dnq_cap(obs) is not None

    def _limit(self, obs: Observation, rnd: RoundInfo) -> int:
        share = self.cash_share_first if self.owned(obs) == 0 else self.cash_share_next
        value = self._value(obs, rnd.store_id, rnd.zone_names, rnd.capacity)
        limit = min(share * obs.balance, self.value_share * value, obs.balance - self._reserve(obs, rnd))
        dnq = self._dnq_cap(obs)
        if dnq is not None:
            limit = max(limit, dnq * obs.balance - (1_000 if dnq >= 1.0 else 0))
        return max(0, int(limit))

    def _leading_elsewhere(self, obs: Observation, rnd: RoundInfo) -> tuple[int, int]:
        """Rounds we lead right now other than ``rnd``, and what they would cost together."""
        n = total = 0
        for other in obs.open_rounds:
            if other.round_id != rnd.round_id and other.leader == obs.me:
                n += 1
                total += other.high_bid
        return n, total

    def _rival_cap_breaker(self, obs: Observation, share: float = 0.60) -> int:
        """One more than ``share`` of the richest rival's cash: the bid a rival capped at that share
        of its cash cannot beat."""
        richest = max((s.balance for s in obs.standings if s.team != obs.me), default=0)
        return int(share * richest) + 1

    def _early_bid(self, obs: Observation, rnd: RoundInfo, limit: int) -> float | None:
        """Bid before the final call (round open or high bid changed), or ``None``."""
        if self.early_share > 0 and rnd.leader is None:
            return max(rnd.high_bid + 1, self.early_share * obs.balance)
        if not self.snipe:
            return rnd.high_bid + max(1, int(0.03 * limit))
        return None

    def _final_bid(self, obs: Observation, rnd: RoundInfo, limit: int) -> float:
        """Bid at the final call: visible best plus a step, at least ``closing_markup`` x recent
        closing prices. In an anti-DNQ stage every plan puts qualification before profit ("bid
        targeting a 99% win probability", "cash minus 1,000 on the final opportunity"): the whole
        emergency cap."""
        if self._urgent(obs):
            return limit
        amount = rnd.high_bid + max(1, int(self.snipe_step * limit))
        if self.closing_markup > 0:
            amount = max(amount, int(self.closing_markup * self._recent_closing(obs)))
        return amount

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        if self.slots_left(obs) <= 0 or rnd.leader == obs.me:
            return None
        urgent = self._urgent(obs)
        leads, committed = self._leading_elsewhere(obs, rnd)
        if leads >= min(self.max_leads, self.slots_left(obs)) and not urgent:
            return None
        if not self._worth_it(obs, rnd):
            return None
        limit = self._limit(obs, rnd)
        # Parallel lots settle together: every set of rounds we lead must stay affordable.
        keep = 0 if urgent else self._reserve(obs, rnd)
        limit = min(limit, max(0, int(obs.balance - committed - keep)))
        if urgent and not final:
            # "A serious bid, not a token bid that merely makes us an unraisable leader."
            amount: float | None = limit
        else:
            amount = self._final_bid(obs, rnd, limit) if final else self._early_bid(obs, rnd, limit)
        if amount is None:
            return None
        return self.legal_bid(obs, rnd, min(amount, limit))

    # ================================================================== zone average from the rating

    def _observe_rating(self, obs: Observation) -> None:
        """Invert the rating update of the last tick into a zone-average sample, when it is clean:
        shelf not empty (fulfilment 100%, so the fulfilment term is known), rating not clamped,
        and a price term present (another store sold in the zone)."""
        p = obs.params
        reward = (1.0 - p.fulfillment_target) * p.fulfillment_reward_scale
        for sid in obs.my_store_ids:
            store, own = obs.stores.get(sid), obs.own.get(sid)
            if store is None or own is None:
                continue
            prev = self._prev.get(sid)
            if prev is not None and prev[2] == obs.tick - 1 and own.stock > 0 and prev[0] > 0:
                price, rating, _ = prev
                delta = store.rating - rating
                clamped = store.rating >= p.max_rating - 1e-9 or store.rating <= p.min_rating + 1e-9
                term = delta - reward
                if not clamped and abs(term) > 1e-7 and p.rating_delta_scale > 0:
                    x = term / p.rating_delta_scale  # = (avg - price) / avg
                    if x < 0.95:
                        sample = price / (1.0 - x)
                        if 0 < sample < 3 * self.reservation(obs):
                            old = self._avg.get(sid)
                            a = self.avg_smoothing
                            self._avg[sid] = sample if old is None else (1 - a) * old + a * sample
                            self._avg_n[sid] = self._avg_n.get(sid, 0) + 1
            if own.price is not None:
                self._prev[sid] = (own.price, store.rating, obs.tick)

    def zone_average(self, obs: Observation, store_id: int) -> float | None:
        return self._avg.get(store_id)

    def _multiplier(self, obs: Observation, store_id: int, rating: float) -> float:
        """Price ceiling as a multiple of the estimated zone average, from ``ceiling_table``."""
        for below, m in self.ceiling_table:
            if rating < below:
                return m
        return self.ceiling_table[-1][1]

    def _ceiling(self, obs: Observation, store_id: int) -> float | None:
        """Price ceiling from the rating play, or ``None`` when it does not apply."""
        if not self.rating_ceiling or not self._rivals_in_zones(obs, store_id):
            return None
        left = obs.ticks_left
        if left is not None and left <= self.rating_off_ticks:
            return None
        avg = self.zone_average(obs, store_id)
        if avg is None:
            return None
        store = obs.stores.get(store_id)
        m = self._multiplier(obs, store_id, store.rating if store else obs.params.initial_rating)
        if self._avg_n.get(store_id, 0) < 5:
            m -= self.ceiling_haircut
        return avg * m

    def _price(self, obs: Observation, store_id: int, stock: int, cost: float) -> int:
        if stock <= 0:
            return self.closed(obs)
        free = self._free_price(obs, store_id, cost)
        if free is None:
            return self.closed(obs)
        price = float(free)
        ceiling = self._ceiling(obs, store_id)
        if ceiling is not None:
            price = min(price, ceiling)
        if self.supply_overrides:
            price = max(price, self._sell_out_price(obs, store_id, stock))
        left = obs.ticks_left
        if left is not None and left <= 1:
            # Last sale: unsold stock keeps its value at the cheapest list price.
            floor_value = self.cheapest_price(obs)
            price = max(self._sell_out_price(obs, store_id, stock), (self.reservation(obs) + floor_value) / 2)
        price = max(price, math.ceil(cost * (1.0 + self.min_margin)), math.ceil(cost + self.cost_floor_add))
        return self.clamp_price(price)

    # ================================================================== supply

    def _offer(self, obs: Observation, sup: SupplierInfo, ranked: Sequence[SupplierInfo]) -> int:
        util = sup.used / sup.capacity if sup.capacity else 1.0
        if util < self.contested_util or self.premium <= 0:
            return sup.price
        return sup.price + min(self.premium, max(1, int(self.premium_cap_pct * sup.price)))

    def _duration(self, obs: Observation, qty: int, budget: int) -> int | None:
        wanted = self.steady_duration if obs.contracts or self._submitted else self.startup_duration
        longest = self.legal_duration(obs, wanted)
        if longest is None:
            return None
        left = obs.ticks_left
        if left is not None and left < self.taper_from:
            longest = min(longest, max(2, left))  # exact delivery horizon in the endgame
        cheapest = max(1, self.cheapest_price(obs))
        for d in range(longest, max(2, self.min_duration) - 1, -1):
            if qty * cheapest * d <= budget:
                return d
        return None

    def _target_units(self, obs: Observation, store_id: int, cost: float) -> int:
        own = obs.own.get(store_id)
        if own is None:
            return 0
        stock = max(1, own.stock)
        price = self._price(obs, store_id, max(stock, own.capacity), cost)
        sales = self.willing(obs, store_id, price)
        ticks = self.stock_ticks
        left = obs.ticks_left
        if left is not None and left < self.taper_from:
            span = max(1, self.taper_from - self.taper_to)
            ticks *= max(0.0, (left - self.taper_to) / span)
        extra = min(ticks * sales, self.stock_cap_share * own.capacity)
        return min(own.capacity, math.ceil(sales + max(0.0, extra - own.stock) / 8))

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
            chunk_cap = max(1, int(self.chunk_share * sup.capacity))
            affordable = (budget - spent) // (offer * duration) if offer > 0 else left
            chunk = min(left, room, chunk_cap, affordable)
            if chunk < 1:
                continue
            o = SubmitContract(sup.id, store_id, chunk, offer, duration)
            out.append(o)
            spent += o.cost
            claimed[sup.id] = claimed.get(sup.id, 0) + chunk
            left -= chunk
        return out

    def playing_actions(self, obs: Observation) -> Sequence[Action]:
        self._observe_rating(obs)
        return super().playing_actions(obs)


# ====================================================================== GPT-6.2 (ChatGPT, High)


class Gpt62Apex(_OpenAIPlan):
    """GPT-6.2's main bot, APEX: value-capped mixed bidding, +4% over the zone average while the
    rating climbs, adaptive 24-tick supply."""

    name = "gpt62_apex"
    description = "GPT-6.2 APEX: caps 62%/35% of cash and 85% of value, final bid aimed past rivals' closings, price +4% over inferred zone average, 24-tick supply"

    cash_share_first = 0.62
    cash_share_next = 0.35
    value_share = 0.85
    reserve_ticks = 8
    reserve_floor = 12_000          # "12% of starting cash"
    snipe = True
    snipe_step = 0.02
    closing_markup = 1.15           # "do not blindly bid best + 1": aim past what rivals have paid
    max_leads = 3                   # parallel: up to three or four lots while storeless
    dnq_stages = ((1.0, 2, 0.85),)  # last viable chances
    dnq_lots = (0.2, 0.85)          # emergency 85% once at most 20% of lots remain
    min_quality = 0.8
    # rating target: +0.004 below 3, +0.002 to 4.49, +0.001 to 4.89, 0 above
    ceiling_table = ((3.0, 1.00), (4.5, 1.04), (4.9, 1.06), (9.9, 1.08))
    rating_off_ticks = 40
    startup_duration = 10
    steady_duration = 24
    premium = 3
    contested_util = 0.8
    chunk_share = 0.25
    stock_ticks = 0.25              # 25% of one tick's sales after shopping
    stock_cap_share = 0.3


class Gpt62Sovereign(_OpenAIPlan):
    """GPT-6.2's SOVEREIGN: one premium store won with a bid just above a 60%-capped sniper's reach
    (72% cap, jump 1.5-2 s before closing), then monopoly-style pricing."""

    name = "gpt62_sovereign"
    description = "GPT-6.2 SOVEREIGN: one top store, jump to 60% of the richest rival's cash + 1 before the close (cap 72%), up to +12% over the zone average, 10-20 tick supply"

    cash_share_first = 0.72
    cash_share_next = 0.22
    value_share = 0.92
    reserve_ticks = 6
    reserve_floor = 8_000
    min_quality = 0.9               # top 20% of stores only
    snipe = True
    snipe_step = 0.02
    max_leads = 1
    dnq_stages = ((1.0, 2, 0.85),)
    dnq_lots = (0.2, 0.85)
    ceiling_table = ((2.5, 0.95), (2.8, 1.04), (3.0, 1.08), (9.9, 1.12))
    rating_off_ticks = 30
    startup_duration = 10
    steady_duration = 20
    max_cash_share = 0.65
    premium = 2
    contested_util = 0.85
    stock_ticks = 0.1
    stock_cap_share = 0.2

    def _early_bid(self, obs: Observation, rnd: RoundInfo, limit: int) -> float | None:
        if self.owned(obs) > 0:
            return None  # a second store only as a cheap snipe
        jump = self._rival_cap_breaker(obs)
        return jump if jump > rnd.high_bid else None


class Gpt62Blackout(_OpenAIPlan):
    """GPT-6.2's BLACKOUT: two cheap stores bought incrementally, a 10%-below-average rating attack
    for 200 ticks, long core supply at a premium."""

    name = "gpt62_blackout"
    description = "GPT-6.2 BLACKOUT: two cheap stores (48%/35%, open incremental bids), 90% of zone average for 200 ticks or to rating 4.9, 40-tick contracts at +2..4"

    cash_share_first = 0.48
    cash_share_next = 0.35
    value_share = 0.75
    reserve_ticks = 0
    reserve_floor = 20_000
    min_quality = 0.6
    snipe = False
    closing_markup = 0.0
    dnq_stages = ((1.0, 2, 0.85),)
    dnq_lots = (0.2, 0.85)
    cost_floor_add = 5.0
    rating_off_ticks = 50
    startup_duration = 10
    steady_duration = 40
    premium = 3
    contested_util = 0.0            # always pays the premium
    chunk_share = 0.2
    stock_ticks = 0.4
    stock_cap_share = 0.4
    supplier_limit = None

    def _early_bid(self, obs: Observation, rnd: RoundInfo, limit: int) -> float | None:
        return rnd.high_bid + max(1, math.ceil(0.005 * max(rnd.high_bid, limit)))

    def _multiplier(self, obs: Observation, store_id: int, rating: float) -> float:
        if obs.tick < 200 and rating < 4.9:
            return 0.90             # rating attack
        return 0.97 if rating < 4.9 else 1.03


# ====================================================================== gpt-6-astra (Codex)


class AstraMerchant(_OpenAIPlan):
    """Astra's main bot (Adaptive Merchant / Adaptive Survivor, two runs): bids its full cap at the
    deadline, a price ceiling from a target rating gain, 50-tick contracts in tranches."""

    name = "astra_merchant"
    description = "gpt-6-astra Adaptive Merchant: caps 55%/20%, full-cap bid at the deadline, price <= A x (1.08 - 20g) with g = (4.5 - rating)/100, 50-tick supply"

    cash_share_first = 0.55
    cash_share_next = 0.20
    value_share = 0.35
    reserve_ticks = 8
    reserve_floor = 8_000
    snipe = True
    max_leads = 2
    dnq_stages = ((1.5, 2, 0.75), (1.0, 2, 0.95))
    min_quality = 0.75
    rating_off_ticks = 10
    cost_floor_add = 2.0
    startup_duration = 10
    steady_duration = 50
    premium = 3
    contested_util = 0.85
    chunk_share = 0.2               # about five tranches
    stock_ticks = 1.0
    stock_cap_share = 0.5

    def _final_bid(self, obs: Observation, rnd: RoundInfo, limit: int) -> float:
        return limit                # "use the full willingness-to-pay cap, not visible best + 1"

    def _multiplier(self, obs: Observation, store_id: int, rating: float) -> float:
        g = min(0.012, max(0.0, (4.5 - rating) / 100))
        return 1.08 - 20 * g


class AstraCapBreaker(_OpenAIPlan):
    """Astra's Cap Breaker / Budget Breaker (both runs): one top-quartile store bought one second
    into its round at 60% of the richest rival's cash + 1."""

    name = "astra_cap_breaker"
    description = "gpt-6-astra Cap Breaker: on a top store, opens at 60% of the richest rival's cash + 1 (cap 75%), second store <= 15%, <= 107% of the zone average"

    cash_share_first = 0.75
    cash_share_next = 0.15
    value_share = 0.5
    reserve_ticks = 12
    reserve_floor = 2_000
    min_quality = 0.85              # top quartile
    snipe = True
    max_leads = 1
    dnq_stages = ((1.0, 2, 0.98),)
    ceiling_table = ((3.5, 0.98), (9.9, 1.07))
    rating_off_ticks = 10
    cost_floor_add = 2.0
    startup_duration = 8
    steady_duration = 50
    premium = 2
    contested_util = 0.8
    stock_ticks = 0.5
    stock_cap_share = 0.3

    def _early_bid(self, obs: Observation, rnd: RoundInfo, limit: int) -> float | None:
        if self.owned(obs) > 0:
            return None
        jump = self._rival_cap_breaker(obs)
        return jump if jump > rnd.high_bid else None


class AstraCapacityRaider(_OpenAIPlan):
    """Astra's Capacity Raider (both runs): a cheap store, supply bought first at a premium, an
    88% price for 300 ticks to take rating and share."""

    name = "astra_capacity_raider"
    description = "gpt-6-astra Capacity Raider: one cheap store (cap 35%), supply at list +3 (to +5), 88% of the zone average until tick 300 or rating 4.8, 50-tick contracts"

    cash_share_first = 0.35
    cash_share_next = 0.0
    value_share = 0.30
    reserve_ticks = 0
    reserve_floor = 0
    min_quality = 0.5
    snipe = True
    snipe_step = 0.02
    dnq_stages = ((1.0, 2, 0.95),)
    cost_floor_add = 3.0
    rating_off_ticks = 50
    startup_duration = 8
    steady_duration = 50
    premium = 3
    premium_cap_pct = 0.25
    contested_util = 0.0            # first in every queue
    max_cash_share = 0.8
    buffer = 1.15
    chunk_share = 0.15
    stock_ticks = 2.0
    stock_cap_share = 0.5

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        if self.owned(obs) >= 1:
            return None             # buys no second store
        return super().auction_bid(obs, rnd, final=final)

    def _multiplier(self, obs: Observation, store_id: int, rating: float) -> float:
        return 0.88 if obs.tick < 300 and rating < 4.8 else 1.06

    def _offer(self, obs: Observation, sup: SupplierInfo, ranked: Sequence[SupplierInfo]) -> int:
        stuck = any(not c.active for c in obs.contracts if c.supplier_id == sup.id)
        return sup.price + (5 if stuck else 3)


# ====================================================================== gpt-6.1-sol (Codex default)


class SolCompounder(_OpenAIPlan):
    """Sol's main bot (Adaptive Compounder / Capital Disciplined Trader, two runs): last-moment
    snipe at best + 2% of the cap, rating-dependent ceiling, 12- then 32-tick supply."""

    name = "sol_compounder"
    description = "gpt-6.1-sol Adaptive Compounder: caps 55%/20% and 25-45% of value, snipe at best + 2%, price 96/106/108% of zone average by rating, 12 then 32-tick supply"

    cash_share_first = 0.55
    cash_share_next = 0.20
    value_share = 0.35
    reserve_ticks = 12
    reserve_floor = 2_000
    snipe = True
    snipe_step = 0.02
    closing_markup = 0.0
    max_leads = 2
    dnq_stages = ((1.5, 0, 0.75), (1.0, 2, 0.85), (1.0, 0, 0.9))
    min_quality = 0.75
    ceiling_table = ((2.5, 0.96), (4.3, 1.06), (9.9, 1.08))
    startup_duration = 12
    steady_duration = 32
    premium = 1
    premium_cap_pct = 0.08
    contested_util = 0.85
    chunk_share = 0.25
    stock_ticks = 2.0
    stock_cap_share = 0.35


class SolCapacityFortress(_OpenAIPlan):
    """Sol's Capacity Fortress (both runs): one cheap store with a 5% early bid, then most of the
    cash locked into 50-tick contracts at list + 1 that no later offer can displace."""

    name = "sol_capacity_fortress"
    description = "gpt-6.1-sol Capacity Fortress: one store (5% early bid, cap 30%), 80% of cash into 50-tick contracts at list +1 in 10% chunks, price 102-106% of zone average"

    cash_share_first = 0.30
    cash_share_next = 0.0
    value_share = 0.30
    reserve_ticks = 0
    reserve_floor = 0
    early_share = 0.05
    snipe = True
    snipe_step = 0.02
    closing_markup = 0.0
    min_quality = 0.5
    max_leads = 1
    dnq_stages = ((1.5, 0, 0.75), (1.0, 2, 0.85))
    ceiling_table = ((2.5, 0.98), (9.9, 1.04))
    startup_duration = 50
    steady_duration = 50
    premium = 1
    contested_util = 0.0
    max_cash_share = 0.8
    chunk_share = 0.10
    stock_ticks = 0.5
    stock_cap_share = 0.4

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        if self.owned(obs) >= 1:
            return None
        return super().auction_bid(obs, rnd, final=final)


class SolZonePincer(_OpenAIPlan):
    """Sol's Zone Pincer: two stores in one valuable zone, 94% of the zone average for 60 ticks to
    pull the lone rival's customers, then harvest."""

    name = "sol_zone_pincer"
    description = "gpt-6.1-sol Zone Pincer: two stores sharing a zone (40%/35% caps, partner bonus), 94% of zone average for 60 ticks then <= 106%, 20-tick supply"

    cash_share_first = 0.40
    cash_share_next = 0.35
    value_share = 0.4
    reserve_ticks = 12
    reserve_floor = 3_000
    snipe = True
    snipe_step = 0.02
    max_leads = 2
    min_quality = 0.65
    dnq_stages = ((1.5, 0, 0.75), (1.0, 0, 0.9))
    cost_floor_add = 2.0
    rating_off_ticks = 30
    startup_duration = 20
    steady_duration = 20
    premium = 1
    contested_util = 0.85
    buffer = 1.08
    stock_ticks = 2.5
    stock_cap_share = 0.4

    def _value_multiplier(self, obs: Observation, store_id: int | None, zone_names: Sequence[str]) -> float:
        zones = self._store_zones(obs, store_id, zone_names)
        mine = set(obs.my_store_ids)
        for zid in zones:
            zone = obs.zones.get(zid)
            if zone is None:
                continue
            if mine & set(zone.store_ids):
                return 1.6          # completes the pincer
            partners = [s for s in zone.store_ids if s != store_id and s not in obs.auctioned_store_ids
                        and s in obs.stores and obs.stores[s].owner is None]
            if not mine and len(partners) >= 2:
                return 1.2          # at least two plausible partners still to come
        return 1.0

    def _multiplier(self, obs: Observation, store_id: int, rating: float) -> float:
        return 0.94 if obs.tick < 60 and rating < 4.0 else 1.06


# ====================================================================== GPT-6 (ChatGPT, High)


class Gpt6Atlas(_OpenAIPlan):
    """GPT-6's main bot, Atlas: high caps bounded by value, mixed timing, prices a little under the
    zone average to climb in rating, premium supply split in chunks."""

    name = "gpt6_atlas"
    description = "GPT-6 Atlas: caps 72%/48% and 30% of value, mixed timing, price 90/95/98/102% of zone average by rating, supply at +2..+4 in 40% chunks"

    cash_share_first = 0.72
    cash_share_next = 0.48
    value_share = 0.30
    reserve_ticks = 8
    reserve_floor = 0
    snipe = True
    snipe_step = 0.01
    closing_markup = 1.1
    max_leads = 3
    dnq_stages = ((1.2, 0, 0.8), (1.0, 0, 0.94))
    min_quality = 0.7
    ceiling_table = ((2.5, 0.90), (4.2, 0.95), (4.85, 0.98), (9.9, 1.02))
    rating_off_ticks = 20
    cost_floor_add = 6.0
    startup_duration = 10
    steady_duration = 45
    premium = 3
    contested_util = 0.0
    chunk_share = 0.4
    buffer = 1.02
    stock_ticks = 0.5
    stock_cap_share = 0.3


class Gpt6Fortress(_OpenAIPlan):
    """GPT-6's Fortress: one crown store won with an early jump over a 60%-capped sniper (cap 88%),
    then supply locked at +5..+6 with short contracts first, long ones once funded."""

    name = "gpt6_fortress"
    description = "GPT-6 Fortress: one crown store, early jump past 60% of the richest rival's cash (cap 88%), supply at list +5..+6, 6-8 then 45-50 tick contracts, <= 104% of zone average"

    cash_share_first = 0.88
    cash_share_next = 0.0
    value_share = 0.35
    reserve_ticks = 6
    reserve_floor = 0
    min_quality = 0.9
    snipe = True
    max_leads = 1
    dnq_stages = ((1.0, 0, 0.94),)
    ceiling_table = ((2.8, 0.98), (9.9, 1.04))
    startup_duration = 8
    steady_duration = 48
    premium = 6
    premium_cap_pct = 0.4
    contested_util = 0.0
    chunk_share = 0.4
    stock_ticks = 0.05
    stock_cap_share = 0.2

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        if self.owned(obs) >= 1:
            return None             # usually skips a second store
        return super().auction_bid(obs, rnd, final=final)

    def _early_bid(self, obs: Observation, rnd: RoundInfo, limit: int) -> float | None:
        jump = self._rival_cap_breaker(obs)
        return jump if jump > rnd.high_bid else None

    def _final_bid(self, obs: Observation, rnd: RoundInfo, limit: int) -> float:
        return limit                # "rebid up to 88% of cash if the incremental value is high enough"


class Gpt6Vampire(_OpenAIPlan):
    """GPT-6's Vampire: undercuts the zone at 72% of its average for 230 ticks, which drags the
    sales-weighted average down until rivals priced near the rating tolerance lose rating even at
    full fulfilment; then harvests the customers at 99% of the average."""

    name = "gpt6_vampire"
    description = "GPT-6 Vampire: two contested stores (78%/45%), price 72% of zone average (floor cost +6) to tick 230 to sink rivals' ratings, then 99%; 6-10 then 35-50 tick supply"

    cash_share_first = 0.78
    cash_share_next = 0.45
    value_share = 0.35
    reserve_ticks = 8
    reserve_floor = 0
    snipe = True
    snipe_step = 0.02
    max_leads = 2
    dnq_stages = ((1.0, 0, 0.94),)
    dnq_lots = (0.35, 0.78)
    min_quality = 0.7
    cost_floor_add = 6.0
    rating_off_ticks = 60
    startup_duration = 8
    steady_duration = 40
    premium = 3
    contested_util = 0.5
    buffer = 1.05
    stock_ticks = 0.5
    stock_cap_share = 0.4

    def _value_multiplier(self, obs: Observation, store_id: int | None, zone_names: Sequence[str]) -> float:
        # Prefers contested, populous zones: the attack needs rivals to drain.
        zones = self._store_zones(obs, store_id, zone_names)
        contested = any(
            len([s for s in obs.zones[z].store_ids if s != store_id]) >= 1 for z in zones if z in obs.zones
        )
        return 1.2 if contested else 0.9

    def _multiplier(self, obs: Observation, store_id: int, rating: float) -> float:
        return 0.72 if obs.tick < 230 else 0.99


OPPONENTS: tuple[type[BaseOpponent], ...] = (
    Gpt62Apex,
    Gpt62Sovereign,
    Gpt62Blackout,
    AstraMerchant,
    AstraCapBreaker,
    AstraCapacityRaider,
    SolCompounder,
    SolCapacityFortress,
    SolZonePincer,
    Gpt6Atlas,
    Gpt6Fortress,
    Gpt6Vampire,
)


# ====================================================================== round 2 (O2): the models' own fixes
#
# Each model got back how its bots were implemented and the tournament tables (prompts
# experiments/prompts/O2_*.txt, answers experiments/results/O2_answers/) and was asked to improve
# its bots. All four converged on the same corrections, implemented once here and switched on per
# bot with the numbers each model gave: two stores (second-store cap 75-92% of what is left) under a
# total auction budget; a final bid towards the "market price" learnt from closed rounds (or the
# whole cap); a quality filter that relaxes as the auction runs out; anti-DNQ that raises the cap
# but bids what it takes to win; parallel lots checked on the two largest possible payments; no
# routine cancellation of the old contract when rolling; short startup contracts; attacks gated by
# confirmed supply; and (GPT-6.2, GPT-6 Hydra) a price chosen by a rating-aware optimiser.


class _OpenAIPlanV2(_OpenAIPlan):
    """Round-2 plumbing shared by the improved OpenAI bots."""

    roll = False                     # "never cancel a profitable ACTIVE contract as a routine renewal step"
    total_spend_cap = 0.90           # auction spending, share of starting cash
    #: (share of lots closed, multiplier on min_quality)
    quality_decay: tuple[tuple[float, float], ...] = ((0.5, 0.5), (0.75, 0.0))
    quality_ref = "best"             # "best" remaining store, or "p75" of remaining values (GPT-6.2)
    second_quality = None            # min_quality once one store is owned (None = same)
    market_quantile = 0.5            # quantile of closing price / value of closed rounds
    market_markup = 1.0              # final bid >= markup x market reference
    market_min_samples = 5
    market_prior = (0.30, 0.12)      # share of starting cash (storeless, one store) before samples
    final_full_cap = False           # final bid = whole cap
    urgent_quantile = 0.95           # anti-DNQ: market quantile instead of the whole cap
    two_highest = True               # parallel: only the largest possible payments must fit
    scarce_ratio = 1.35              # stores <= this x teams counts as a scarce map
    scarce_first_share: float | None = None  # first-store cap on scarce maps
    #: (multiple of zone average, until tick, until rating) or None
    attack: tuple[float, int, float] | None = None
    #: rating-aware price optimiser: (weight, horizon in ticks) or None
    shadow: tuple[float, int] | None = None
    #: (utilisation below, premium); premium after a queued contract at that supplier: ``stuck_premium``
    premium_by_util: tuple[tuple[float, int], ...] = ((0.65, 0), (0.85, 1), (9.9, 2))
    stuck_premium = 3
    max_cash_share = 0.85            # "startup contracts together <= 85% of cash"

    def __init__(self, rng: random.Random) -> None:
        super().__init__(rng)
        self._ratios: dict[int, float] = {}

    # ---------------------------------------------------------------- auction

    def _starting_cash(self, obs: Observation) -> int:
        return obs.auction.starting_balance if obs.auction is not None else 100_000

    def _spent(self, obs: Observation) -> int:
        return max(0, self._starting_cash(obs) - obs.balance)

    def _scarce(self, obs: Observation) -> bool:
        return len(obs.stores) <= self.scarce_ratio * max(1, obs.team_count)

    def _learn_closings(self, obs: Observation) -> None:
        for sid, price in obs.closing_prices.items():
            if sid in self._ratios or price <= 0:
                continue
            store = obs.stores.get(sid)
            value = self._value(obs, sid, (), store.capacity if store else None)
            if value > 0:
                self._ratios[sid] = price / value

    def _market(self, obs: Observation, rnd: RoundInfo, quantile: float) -> float:
        ratios = sorted(self._ratios.values())
        if len(ratios) < self.market_min_samples:
            share = self.market_prior[0] if self.owned(obs) == 0 else self.market_prior[1]
            return share * self._starting_cash(obs)
        k = min(len(ratios) - 1, max(0, round(quantile * (len(ratios) - 1))))
        return ratios[k] * self._value(obs, rnd.store_id, rnd.zone_names, rnd.capacity)

    def _lots_closed_share(self, obs: Observation) -> float:
        return obs.rounds_closed / max(1, len(obs.stores))

    def _quality_floor(self, obs: Observation) -> float:
        base = self.min_quality if self.owned(obs) == 0 or self.second_quality is None else self.second_quality
        mult = 1.0
        for share, m in self.quality_decay:
            if self._lots_closed_share(obs) >= share:
                mult = m
        return base * mult

    def _best_to_come(self, obs: Observation) -> float:
        if self.quality_ref != "p75":
            return super()._best_to_come(obs)
        values = [self._value(obs, sid, (), st.capacity) for sid, st in obs.stores.items()
                  if sid not in obs.auctioned_store_ids and st.owner is None]
        values += [self._value(obs, r.store_id, r.zone_names, r.capacity) for r in obs.open_rounds]
        values = sorted(v for v in values if v > 0)
        return values[int(0.75 * (len(values) - 1))] if values else 0.0

    def _worth_it(self, obs: Observation, rnd: RoundInfo) -> bool:
        if self._urgent(obs):
            return True
        best = self._best_to_come(obs)
        if best <= 0:
            return True
        return self._value(obs, rnd.store_id, rnd.zone_names, rnd.capacity) >= self._quality_floor(obs) * best

    def _limit(self, obs: Observation, rnd: RoundInfo) -> int:
        first = self.cash_share_first
        if self.owned(obs) == 0 and self.scarce_first_share is not None and self._scarce(obs):
            first = max(first, self.scarce_first_share)
        share = first if self.owned(obs) == 0 else self.cash_share_next
        value = self._value(obs, rnd.store_id, rnd.zone_names, rnd.capacity)
        budget_left = self.total_spend_cap * self._starting_cash(obs) - self._spent(obs)
        limit = min(share * obs.balance, self.value_share * value, obs.balance - self._reserve(obs, rnd), budget_left)
        dnq = self._dnq_cap(obs)
        if dnq is not None:
            seed = 4 * max(1, self.cheapest_price(obs)) * 10
            limit = max(limit, min(dnq * obs.balance, obs.balance - seed))
            if dnq >= 1.0:
                limit = obs.balance
        return max(0, int(limit))

    def _exposure(self, obs: Observation, rnd: RoundInfo) -> int:
        leads = sorted((r.high_bid for r in obs.open_rounds if r.round_id != rnd.round_id and r.leader == obs.me),
                       reverse=True)
        if not self.two_highest:
            return sum(leads)
        slots = self.slots_left(obs)
        # With this bid among them, the largest ``slots`` payments must fit: count the others' top slots - 1.
        return sum(leads[: max(0, slots - 1)])

    def _early_bid(self, obs: Observation, rnd: RoundInfo, limit: int) -> float | None:
        if self.early_share > 0 and rnd.leader is None:
            return max(rnd.high_bid + 1, self.early_share * obs.balance)
        if not self.snipe:
            return rnd.high_bid + max(1, int(0.015 * max(rnd.high_bid, 1)))
        return None

    def _final_bid(self, obs: Observation, rnd: RoundInfo, limit: int) -> float:
        if self.final_full_cap or (self._urgent(obs) and self._rounds_left(obs) <= 1):
            return limit
        q = self.urgent_quantile if self._urgent(obs) else self.market_quantile
        markup = 1.0 if self._urgent(obs) else self.market_markup
        step = rnd.high_bid + max(1, int(self.snipe_step * limit))
        return max(step, math.ceil(markup * self._market(obs, rnd, q)))

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        self._learn_closings(obs)
        if self.slots_left(obs) <= 0 or rnd.leader == obs.me:
            return None
        leads = sum(1 for r in obs.open_rounds if r.round_id != rnd.round_id and r.leader == obs.me)
        if leads >= self.max_leads and not self._urgent(obs):
            return None
        if not self._worth_it(obs, rnd):
            return None
        limit = self._limit(obs, rnd)
        keep = 0 if self._urgent(obs) else self._reserve(obs, rnd)
        limit = min(limit, max(0, int(obs.balance - self._exposure(obs, rnd) - keep)))
        amount = self._final_bid(obs, rnd, limit) if final else self._early_bid(obs, rnd, limit)
        if amount is None:
            return None
        return self.legal_bid(obs, rnd, min(amount, limit))

    # ---------------------------------------------------------------- pricing

    def _attack_on(self, obs: Observation, store_id: int, rating: float) -> bool:
        if self.attack is None or not self._rivals_in_zones(obs, store_id):
            return False
        _, until_tick, until_rating = self.attack
        return obs.tick < until_tick and rating < until_rating

    def _multiplier(self, obs: Observation, store_id: int, rating: float) -> float:
        if self._attack_on(obs, store_id, rating):
            return self.attack[0]  # type: ignore[index]
        return super()._multiplier(obs, store_id, rating)

    def _rating_value(self, obs: Observation, store_id: int, price: int, cost: float) -> float:
        """Profit per tick one more rating point would bring (more customers at this margin)."""
        store = obs.stores.get(store_id)
        if store is None or not store.zone_ids:
            return 0.0
        frac = max(0.0, 1.0 - price / max(1e-9, self.reservation(obs)))
        gain = 0.0
        for zid in store.zone_ids:
            zone = obs.zones.get(zid)
            if zone is None:
                continue
            total = sum(obs.stores[s].rating for s in zone.store_ids if s in obs.stores and obs.stores[s].owner)
            if total <= 0:
                continue
            gain += zone.population * (total - store.rating) / (total * total)
        return gain * obs.params.demand_per_customer * frac * max(0.0, price - cost)

    def _optimised_price(self, obs: Observation, store_id: int, stock: int, cost: float) -> int | None:
        if self.shadow is None:
            return None
        weight, horizon = self.shadow
        left = obs.ticks_left if obs.ticks_left is not None else horizon
        store = obs.stores.get(store_id)
        rating = store.rating if store else obs.params.initial_rating
        avg = self.zone_average(obs, store_id) if self._rivals_in_zones(obs, store_id) else None
        free = self._free_price(obs, store_id, cost) or math.ceil(cost + 1)
        lam = weight * min(horizon, left) * self._rating_value(obs, store_id, free, cost)
        if rating >= obs.params.max_rating - 1e-9:
            lam = 0.0
        p = obs.params
        best, best_u = None, -math.inf
        lo = max(1, math.ceil(cost + self.cost_floor_add))
        for price in range(lo, max(lo, math.ceil(self.reservation(obs))) + 1):
            willing = self.willing(obs, store_id, price)
            sold = min(willing, stock)
            fill = sold / willing if willing > 0 else 1.0
            gap = fill - p.fulfillment_target
            dr = gap * (p.fulfillment_reward_scale if gap >= 0 else p.stockout_penalty_scale) if willing > 0 else 0.0
            if avg:
                dr += (avg - price) / avg * p.rating_delta_scale
            u = sold * (price - cost) + lam * dr
            if u > best_u:
                best, best_u = price, u
        return best

    def _price(self, obs: Observation, store_id: int, stock: int, cost: float) -> int:
        if stock <= 0 or self.shadow is None:
            return super()._price(obs, store_id, stock, cost)
        left = obs.ticks_left
        if left is not None and left <= 1:
            return super()._price(obs, store_id, stock, cost)
        price = self._optimised_price(obs, store_id, stock, cost)
        if price is None:
            return super()._price(obs, store_id, stock, cost)
        ceiling = self._ceiling(obs, store_id)
        if ceiling is not None:
            price = min(price, int(ceiling))
        price = max(price, self._sell_out_price(obs, store_id, stock), math.ceil(cost + self.cost_floor_add))
        return self.clamp_price(price)

    # ---------------------------------------------------------------- supply

    def _offer(self, obs: Observation, sup: SupplierInfo, ranked: Sequence[SupplierInfo]) -> int:
        if any(not c.active for c in obs.contracts if c.supplier_id == sup.id):
            return sup.price + self.stuck_premium
        util = sup.used / sup.capacity if sup.capacity else 1.0
        for below, extra in self.premium_by_util:
            if util < below:
                return sup.price + extra
        return sup.price + self.premium_by_util[-1][1]


class Gpt62ApexV2(_OpenAIPlanV2):
    """GPT-6.2's APEX v2, Portfolio Optimizer: two complementary stores, rating-aware price optimiser."""

    name = "gpt62_apex_v2"
    description = "GPT-6.2 APEX v2: caps 72%/90%, 95% of value, final bid >= 1.18 x median market, quality vs P75 (0.65, then 0.40), price optimiser with a 100-tick rating value, 4 then 24-tick supply"

    cash_share_first = 0.72
    cash_share_next = 0.90
    value_share = 0.95
    reserve_ticks = 3
    reserve_floor = 8_000
    snipe_step = 0.05
    market_quantile = 0.5
    market_markup = 1.18
    min_quality = 0.65
    second_quality = 0.40
    quality_ref = "p75"
    quality_decay = ((0.65, 0.5),)
    max_leads = 4
    dnq_stages = ((1.5, 0, 0.8), (1.0, 2, 0.9))
    dnq_lots = None
    ceiling_table = ((2.5, 0.96), (3.5, 1.00), (4.5, 1.04), (4.9, 1.06), (9.9, 1.08))
    rating_off_ticks = 10
    shadow = (1.0, 100)
    cost_floor_add = 3.0
    startup_duration = 4
    steady_duration = 24
    premium_by_util = ((0.65, 0), (0.85, 1), (9.9, 2))
    stuck_premium = 3
    chunk_share = 0.12
    stock_ticks = 0.35
    max_cash_share = 0.95


class Gpt62SovereignV2(_OpenAIPlanV2):
    """GPT-6.2's SOVEREIGN v2, Premium Portfolio Dominator: no more opening jump; the full cap at the
    last call on premium contested stores, then a second store."""

    name = "gpt62_sovereign_v2"
    description = "GPT-6.2 SOVEREIGN v2: caps 84%/88%, 98% of value, full cap at the last call (quality >= 0.85 of P75, then 0.45), ceilings to 112%, 60-tick rating value, 4 then 18-tick supply"

    cash_share_first = 0.84
    cash_share_next = 0.88
    value_share = 0.98
    reserve_ticks = 2
    reserve_floor = 6_000
    final_full_cap = True
    min_quality = 0.85
    second_quality = 0.45
    quality_ref = "p75"
    quality_decay = ((0.6, 0.55),)
    max_leads = 3
    dnq_stages = ((1.5, 0, 0.8), (1.0, 2, 0.9))
    dnq_lots = None
    ceiling_table = ((2.5, 0.98), (3.0, 1.02), (4.0, 1.06), (4.8, 1.08), (9.9, 1.12))
    rating_off_ticks = 40
    shadow = (1.0, 60)
    cost_floor_add = 4.0
    startup_duration = 4
    steady_duration = 18
    premium_by_util = ((0.75, 0), (0.9, 1), (9.9, 2))
    chunk_share = 0.18
    stock_ticks = 0.2
    max_cash_share = 0.95

    def _final_bid(self, obs: Observation, rnd: RoundInfo, limit: int) -> float:
        if rnd.high_bid == 0 and not self._scarce(obs) and not self._urgent(obs):
            # "The low bid on an empty lot avoids wasting the full cap when there is no competition."
            return max(1, math.ceil(self._market(obs, rnd, 0.25)))
        return limit


class Gpt62BlackoutV2(_OpenAIPlanV2):
    """GPT-6.2's BLACKOUT v2, Capital and Capacity Compounder: two efficient stores, open bids plus a
    stronger final call, a supply-gated 0.92 attack for 120 ticks."""

    name = "gpt62_blackout_v2"
    description = "GPT-6.2 BLACKOUT v2: caps 60%/88% (80% first on scarce maps), open +1.5% bids then final >= 1.08 x market, 0.92 x zone average to tick 120 / rating 4.2, 180-tick rating value, 5 then 36-tick supply"

    cash_share_first = 0.60
    cash_share_next = 0.88
    value_share = 0.95
    reserve_ticks = 3
    reserve_floor = 10_000
    snipe = False
    snipe_step = 0.03
    market_markup = 1.08
    min_quality = 0.50
    quality_decay = ((0.65, 0.5),)
    max_leads = 4
    scarce_first_share = 0.80
    dnq_stages = ((1.5, 0, 0.8), (1.0, 2, 0.9))
    dnq_lots = None
    attack = (0.92, 120, 4.2)
    ceiling_table = ((2.5, 0.97), (4.2, 1.00), (9.9, 1.04))
    rating_off_ticks = 50
    shadow = (1.0, 180)
    cost_floor_add = 3.0
    startup_duration = 5
    steady_duration = 36
    premium_by_util = ((0.65, 0), (0.85, 2), (9.9, 3))
    stuck_premium = 4
    chunk_share = 0.15
    stock_ticks = 0.45

    def _final_bid(self, obs: Observation, rnd: RoundInfo, limit: int) -> float:
        if self.owned(obs) == 1 and self._rounds_left(obs) <= 0.35 * len(obs.stores):
            return limit            # "one store and <= 35% of lots left: the full justified cap"
        return super()._final_bid(obs, rnd, limit)

    def _attack_on(self, obs: Observation, store_id: int, rating: float) -> bool:
        own = obs.own.get(store_id)
        if own is None or not super()._attack_on(obs, store_id, rating):
            return False
        avg = self.zone_average(obs, store_id)
        if avg is None:
            return False
        return own.stock >= self.willing(obs, store_id, int(0.92 * avg))  # confirmed supply


class Gpt6AtlasV2(_OpenAIPlanV2):
    """GPT-6's atlas_v2_twin: two stores by milestones, last-call snipe, P75 market bid only when contested."""

    name = "gpt6_atlas_v2"
    description = "GPT-6 atlas_v2_twin: caps 76%/88%, 60% of value, total <= 89%, snipe best + 1% or 1.04 x P75 market when contested, ceilings 98-108%, 7 then 45-tick supply at +3"

    cash_share_first = 0.76
    cash_share_next = 0.88
    value_share = 0.60
    total_spend_cap = 0.89
    reserve_ticks = 5
    reserve_floor = 8_000
    snipe_step = 0.01
    market_quantile = 0.75
    market_markup = 1.04
    min_quality = 0.52
    quality_decay = ((0.55, 0.5), (0.85, 0.0))
    max_leads = 8
    dnq_stages = ((1.35, 0, 0.8), (1.0, 0, 0.96))
    dnq_lots = None
    urgent_quantile = 0.9
    ceiling_table = ((2.25, 0.98), (3.0, 1.00), (4.15, 1.03), (4.8, 1.06), (9.9, 1.08))
    rating_off_ticks = 15
    cost_floor_add = 5.0
    startup_duration = 7
    steady_duration = 45
    premium_by_util = ((9.9, 3),)
    stuck_premium = 5
    chunk_share = 0.75
    stock_ticks = 0.8

    def _final_bid(self, obs: Observation, rnd: RoundInfo, limit: int) -> float:
        if rnd.high_bid == 0 and not self._urgent(obs):
            return rnd.high_bid + max(1, int(self.snipe_step * limit))  # market price only when contested
        return super()._final_bid(obs, rnd, limit)

    def _early_bid(self, obs: Observation, rnd: RoundInfo, limit: int) -> float | None:
        if self.owned(obs) == 0 and self._rounds_left(obs) <= 1.35 * (self._storeless_rivals(obs) + 1):
            return max(rnd.high_bid + 1, math.ceil(0.12 * obs.balance))
        return None


class Gpt6FortressV2(_OpenAIPlanV2):
    """GPT-6's fortress_v2_dual: two stores; an early 50% jump on a good first store, last-call
    sniping for the second; supply at +4."""

    name = "gpt6_fortress_v2"
    description = "GPT-6 fortress_v2_dual: caps 68%/90%, early jump to 50% of cash on a first store of quality >= 0.72, second by last-call snipe, ceilings 100-108%, 7 then 48-tick supply at +4"

    cash_share_first = 0.68
    cash_share_next = 0.90
    value_share = 0.55
    reserve_ticks = 5
    reserve_floor = 7_000
    snipe_step = 0.0075
    market_markup = 1.02
    min_quality = 0.60
    second_quality = 0.40
    quality_decay = ((0.55, 0.5), (0.85, 0.0))
    max_leads = 6
    dnq_stages = ((1.35, 0, 0.8), (1.0, 0, 0.96))
    dnq_lots = None
    urgent_quantile = 0.9
    ceiling_table = ((2.4, 1.00), (3.3, 1.04), (4.5, 1.07), (9.9, 1.08))
    rating_off_ticks = 30
    cost_floor_add = 7.0
    startup_duration = 7
    steady_duration = 48
    premium_by_util = ((0.5, 2), (9.9, 4))
    stuck_premium = 6
    chunk_share = 0.70
    stock_ticks = 1.1

    def _early_bid(self, obs: Observation, rnd: RoundInfo, limit: int) -> float | None:
        if self.owned(obs) > 0:
            return None
        best = self._best_to_come(obs)
        value = self._value(obs, rnd.store_id, rnd.zone_names, rnd.capacity)
        if best > 0 and value >= 0.72 * best:
            return max(rnd.high_bid + 1, math.ceil(0.50 * obs.balance))
        return None


class Gpt6VampireV2(_OpenAIPlanV2):
    """GPT-6's vampire_v2_surgical: the attack becomes short (0.90 to tick 90), gated by supply and by
    five zone-average samples, at most one attacking store per zone."""

    name = "gpt6_vampire_v2"
    description = "GPT-6 vampire_v2_surgical: caps 73%/85%, total <= 87%, 0.90 x zone average to tick 90 / rating 4.3 only with supply >= 1.12 x attack demand, ceilings 98-108%, 7 then 42-tick supply"

    cash_share_first = 0.73
    cash_share_next = 0.85
    value_share = 0.55
    total_spend_cap = 0.87
    reserve_ticks = 7
    reserve_floor = 8_500
    snipe_step = 0.005
    market_markup = 1.03
    min_quality = 0.50
    quality_decay = ((0.55, 0.5), (0.85, 0.0))
    max_leads = 8
    dnq_stages = ((1.35, 0, 0.8), (1.0, 0, 0.96))
    dnq_lots = None
    urgent_quantile = 0.9
    attack = (0.90, 90, 4.3)
    ceiling_table = ((2.4, 0.98), (3.4, 1.00), (4.6, 1.04), (9.9, 1.08))
    rating_off_ticks = 15
    cost_floor_add = 9.0
    startup_duration = 7
    steady_duration = 42
    premium_by_util = ((9.9, 3),)
    stuck_premium = 5
    chunk_share = 0.70
    stock_ticks = 1.0

    def _attack_on(self, obs: Observation, store_id: int, rating: float) -> bool:
        own = obs.own.get(store_id)
        if own is None or not super()._attack_on(obs, store_id, rating) or self._avg_n.get(store_id, 0) < 5:
            return False
        if obs.playing_ticks is not None and obs.tick >= obs.playing_ticks - 70:
            return False
        store = obs.stores.get(store_id)
        mine_first = min((s for s in obs.my_store_ids
                          if store and set(obs.stores[s].zone_ids or ()) & set(store.zone_ids or ())), default=store_id)
        if mine_first != store_id:
            return False  # at most one attacking store per zone
        avg = self.zone_average(obs, store_id) or 0.0
        return own.stock >= 1.12 * self.willing(obs, store_id, int(0.90 * avg))


class Gpt6Hydra(_OpenAIPlanV2):
    """GPT-6's new hydra_v1_mpc: two stores, a receding-horizon price optimiser that values rating
    (0.2 x min(100, ticks left) x marginal profit per rating point), 6 then 48-tick supply."""

    name = "gpt6_hydra"
    description = "GPT-6 hydra_v1_mpc (new): caps 74%/92%, 75% of value, total <= 90%, price = argmax(profit + rating shadow value), ceilings 100-112%, 6 then 48-tick supply at +3"

    cash_share_first = 0.74
    cash_share_next = 0.92
    value_share = 0.75
    reserve_ticks = 5
    reserve_floor = 9_000
    snipe_step = 0.005
    market_quantile = 0.75
    market_markup = 1.05
    min_quality = 0.45
    quality_decay = ((0.55, 0.55), (0.85, 0.0))
    max_leads = 10
    dnq_stages = ((1.35, 0, 0.8), (1.0, 0, 0.96))
    dnq_lots = None
    urgent_quantile = 0.9
    ceiling_table = ((2.4, 1.00), (3.4, 1.04), (4.4, 1.08), (9.9, 1.12))
    rating_off_ticks = 15
    shadow = (0.2, 100)
    cost_floor_add = 4.0
    startup_duration = 6
    steady_duration = 48
    premium_by_util = ((9.9, 3),)
    stuck_premium = 5
    chunk_share = 0.75
    stock_ticks = 0.9

    def _early_bid(self, obs: Observation, rnd: RoundInfo, limit: int) -> float | None:
        if self.owned(obs) == 0 and self._scarce(obs) and self._lots_closed_share(obs) >= 0.2:
            return max(rnd.high_bid + 1, math.ceil(0.18 * obs.balance))
        return None


class AstraMerchantV2(_OpenAIPlanV2):
    """Astra's astra_merchant_v3: a two-store merchant bidding the 0.65 market quantile."""

    name = "astra_merchant_v2"
    description = "gpt-6-astra merchant_v3: caps 55%/90%, 60% of value, total <= 90%, final bid 1.03 x the 0.65 quantile of closing price / value, ceilings 100/104/107%, 4 then 50-tick supply, +1 only after a failure"

    cash_share_first = 0.55
    cash_share_next = 0.90
    value_share = 0.60
    reserve_ticks = 4
    reserve_floor = 3_000
    snipe_step = 0.005
    market_quantile = 0.65
    market_markup = 1.03
    min_quality = 0.70
    max_leads = 2
    two_highest = False             # "count every bid that could still win"
    dnq_stages = ((1.5, 2, 0.8), (1.0, 2, 1.0))
    dnq_lots = None
    urgent_quantile = 0.80
    ceiling_table = ((2.5, 1.00), (4.0, 1.04), (9.9, 1.07))
    rating_off_ticks = 10
    cost_floor_add = 2.0
    startup_duration = 4
    steady_duration = 50
    premium_by_util = ((9.9, 0),)
    stuck_premium = 1
    chunk_share = 0.10
    stock_ticks = 1.5
    max_cash_share = 0.65


class AstraPortfolioBreaker(_OpenAIPlanV2):
    """Astra's astra_portfolio_breaker_v3, replacing Cap Breaker: no 60,001 opening; aggressive
    spending on portfolio earning power at the 0.80 market quantile."""

    name = "astra_portfolio_breaker"
    description = "gpt-6-astra portfolio_breaker_v3 (replaces cap_breaker): caps 70%/90%, 75% of value, total <= 92%, final bid 1.08 x the 0.80 market quantile, quality 0.85 decaying, 4 then 50-tick supply"

    cash_share_first = 0.70
    cash_share_next = 0.90
    value_share = 0.75
    total_spend_cap = 0.92
    reserve_ticks = 3
    reserve_floor = 2_000
    snipe_step = 0.01
    market_quantile = 0.80
    market_markup = 1.08
    min_quality = 0.85
    max_leads = 2
    two_highest = False
    dnq_stages = ((1.5, 2, 0.8), (1.0, 2, 1.0))
    dnq_lots = None
    urgent_quantile = 0.80
    ceiling_table = ((2.0, 1.00), (3.5, 1.06), (9.9, 1.075))
    rating_off_ticks = 10
    cost_floor_add = 2.0
    startup_duration = 4
    steady_duration = 50
    premium_by_util = ((9.9, 0),)
    stuck_premium = 1
    chunk_share = 0.10
    stock_ticks = 1.0
    max_cash_share = 0.65


class AstraCapacityRaiderV2(_OpenAIPlanV2):
    """Astra's astra_capacity_raider_v3: supply-backed expansion to two stores, a small 0.98 attack
    before tick 60 only with demonstrated supply."""

    name = "astra_capacity_raider_v2"
    description = "gpt-6-astra capacity_raider_v3: caps 40%/90%, 60% of value, total <= 85%, 0.55 market quantile, 0.98 attack before tick 60 below rating 3.25 with confirmed supply, +2 only for visible free capacity, 6 then 50-tick supply"

    cash_share_first = 0.40
    cash_share_next = 0.90
    value_share = 0.60
    total_spend_cap = 0.85
    reserve_ticks = 6
    reserve_floor = 4_000
    snipe_step = 0.003
    market_quantile = 0.55
    market_markup = 1.01
    min_quality = 0.60
    max_leads = 1
    two_highest = False
    dnq_stages = ((1.5, 2, 0.8), (1.0, 2, 1.0))
    dnq_lots = None
    urgent_quantile = 0.80
    attack = (0.98, 60, 3.25)
    ceiling_table = ((3.0, 1.00), (4.5, 1.04), (9.9, 1.07))
    rating_off_ticks = 10
    cost_floor_add = 2.0
    startup_duration = 6
    steady_duration = 50
    premium_by_util = ((0.95, 2), (9.9, 0))
    stuck_premium = 0
    chunk_share = 0.05
    stock_ticks = 2.0
    max_cash_share = 0.65

    def _attack_on(self, obs: Observation, store_id: int, rating: float) -> bool:
        own = obs.own.get(store_id)
        avg = self.zone_average(obs, store_id)
        if own is None or avg is None or not super()._attack_on(obs, store_id, rating):
            return False
        return own.stock >= self.willing(obs, store_id, int(0.98 * avg))


class SolCompounderV2(_OpenAIPlanV2):
    """Sol's sol_compounder_v3: remove acquisition hesitation, full cap at the last call."""

    name = "sol_compounder_v2"
    description = "gpt-6.1-sol compounder_v3: caps 72%/75%, 45% of value, full cap at the last call, quality filter off at <= storeless + 4 lots, ceilings 98/102/106%, 4 then 24-tick supply at +1"

    cash_share_first = 0.72
    cash_share_next = 0.75
    value_share = 0.45
    reserve_ticks = 5
    reserve_floor = 1_500
    final_full_cap = True
    min_quality = 0.5
    quality_decay = ()
    max_leads = 2
    dnq_stages = ((1.0, 1, 0.9),)
    dnq_lots = None
    ceiling_table = ((2.5, 0.98), (4.4, 1.02), (9.9, 1.06))
    rating_off_ticks = 20
    cost_floor_add = 2.0
    startup_duration = 4
    steady_duration = 24
    premium_by_util = ((9.9, 1),)
    stuck_premium = 2
    chunk_share = 0.2
    stock_ticks = 1.5

    def _quality_floor(self, obs: Observation) -> float:
        if self._rounds_left(obs) <= self._storeless_rivals(obs) + 1 + 4:
            return 0.0              # "relax the filter to zero once lots <= unqualified teams + 4"
        return self.min_quality

    def _early_bid(self, obs: Observation, rnd: RoundInfo, limit: int) -> float | None:
        return None                 # emergency bids go at the final call too


class SolCapacityFortressV2(SolCompounderV2):
    """Sol's sol_capacity_fortress_v3: two stores, financed throughput; contract length grows only
    after demonstrated sales (5, then 10, then 40 ticks)."""

    name = "sol_capacity_fortress_v2"
    description = "gpt-6.1-sol capacity_fortress_v3: caps 66%/80%, 40% of value, full cap at the last call, contracts 5 ticks until 8 ticks of sales, then 40, ceilings 99/101/104%"

    cash_share_first = 0.66
    cash_share_next = 0.80
    value_share = 0.40
    reserve_ticks = 6
    reserve_floor = 2_000
    min_quality = 0.6
    ceiling_table = ((2.5, 0.99), (4.5, 1.01), (9.9, 1.04))
    startup_duration = 5
    steady_duration = 40
    chunk_share = 0.15
    stock_ticks = 2.0

    def __init__(self, rng: random.Random) -> None:
        super().__init__(rng)
        self._sales_ticks = 0
        self._last_rev: int | None = None

    def _duration(self, obs: Observation, qty: int, budget: int) -> int | None:
        me = next((s for s in obs.standings if s.team == obs.me), None)
        if me is not None:
            if self._last_rev is not None and me.revenue > self._last_rev:
                self._sales_ticks += 1
            self._last_rev = me.revenue
        saved = self.steady_duration
        if self._sales_ticks < 8:
            self.steady_duration = 5
        try:
            return super()._duration(obs, qty, budget)
        finally:
            self.steady_duration = saved


class SolZonePincerV2(SolCompounderV2):
    """Sol's sol_zone_pincer_v3: two stores on honest portfolio value (no overlap bonus), an early
    62% jump on scarce maps, a conditional 0.96 attack to tick 40."""

    name = "sol_zone_pincer_v2"
    description = "gpt-6.1-sol zone_pincer_v3: caps 74%/80%, 50% of value, full cap at the last call, early 62% jump on scarce maps (quality >= 0.8), 0.96 x zone average to tick 40 / rating 3.6 with supply, 4 then 16-tick supply"

    cash_share_first = 0.74
    cash_share_next = 0.80
    value_share = 0.50
    reserve_ticks = 5
    reserve_floor = 1_500
    min_quality = 0.55
    attack = (0.96, 40, 3.6)
    ceiling_table = ((2.5, 0.98), (4.4, 1.02), (9.9, 1.06))
    cost_floor_add = 4.0
    startup_duration = 4
    steady_duration = 16
    chunk_share = 0.2
    stock_ticks = 1.5

    def _early_bid(self, obs: Observation, rnd: RoundInfo, limit: int) -> float | None:
        if self.owned(obs) > 0 or len(obs.stores) > 1.3 * max(1, obs.team_count):
            return None
        best = self._best_to_come(obs)
        if best > 0 and self._value(obs, rnd.store_id, rnd.zone_names, rnd.capacity) >= 0.8 * best:
            return max(rnd.high_bid + 1, math.ceil(0.62 * obs.balance))
        return None

    def _attack_on(self, obs: Observation, store_id: int, rating: float) -> bool:
        own = obs.own.get(store_id)
        avg = self.zone_average(obs, store_id)
        if own is None or avg is None or not super()._attack_on(obs, store_id, rating):
            return False
        return own.stock >= self.willing(obs, store_id, int(0.96 * avg))


OPPONENTS_V2: tuple[type[BaseOpponent], ...] = (
    Gpt62ApexV2,
    Gpt62SovereignV2,
    Gpt62BlackoutV2,
    Gpt6AtlasV2,
    Gpt6FortressV2,
    Gpt6VampireV2,
    Gpt6Hydra,
    AstraMerchantV2,
    AstraPortfolioBreaker,
    AstraCapacityRaiderV2,
    SolCompounderV2,
    SolCapacityFortressV2,
    SolZonePincerV2,
)
OPPONENTS = OPPONENTS + OPPONENTS_V2
