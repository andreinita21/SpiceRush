"""`4:44_comeback` (first built as `enhanced_v4`, which stays as an alias): `gemini-carbon` with what
five practice matches against other teams' bots showed (docs/EXPERIMENTS.md, E47). Three decisions
change; each has its own switch in ``[strategy."4:44_comeback"]``, and with all of them off,
``evidence_premium`` 0 and ``parallel_seed_share`` 0.025 the strategy is `gemini-carbon`.

The name has a colon in it, which an environment variable's name cannot carry: a setting given
through the environment or through an arena spec goes to the alias table, ``[strategy.enhanced_v4]``
(``SPICEBOT_STRATEGY__ENHANCED_V4__LATE_GUARD=0.5``), which is read over the named one.

1. **A cash-poor start that grows as fast as the leaders' did** (``growth_start``). After the
   auction the bot has a few thousand credits and customers for ten times that. The shop sized
   every order for the whole demand of one store and took the shortest contract that paid for it:
   in the first practice match the larger store sold 170 units a tick at 36 on 3-tick contracts
   (1.4 times the list price per unit delivered) while the smaller one stood closed, and the cash
   grew 9% a tick. The bots that finished above us started with less cash and grew twice as fast:
   fewer units, on 5-tick contracts, in both stores, sold at 45-50 while they were scarce.
   While cash cannot pay for all the units, the contract length is now the one with the highest
   return on the cash it ties up, counted with the price customers pay when the goods are that
   scarce (the fewer units a length leaves us, the dearer each sells), and the cash is shared
   between the stores in proportion to what each lacks.

2. **A first store is at risk when rivals can still outbid us, not when they have free slots**
   (``cash_risk``). `enhanced_v2` handed its first purchase to the adaptive strategy as soon as
   the rivals' free slots were as many as the stores left. With teams in the lobby that never bid
   (24 and 27 counted, 20 playing) that was true from the first round, and the bot paid 26,596
   for a store of 117 customers in round 4 of the first practice match; with the exact count it
   became true as soon as two stores had found no buyer. A rival can keep us from a store only by
   bidding more than all our cash, and each rival with that much can do so once: the first store
   is at risk when the rounds still to come, less those rivals, are fewer than
   ``risk_margin_rounds`` (and, as before, in the last ``safety_rounds``). One round at a time
   only: with rounds open together the adaptive rule stays.

3. **The bid is what this auction says the store takes, not the whole ceiling**
   (``shade_to_market``, one round at a time; rounds open together stay as they are).
   `enhanced_v2` chooses the stores worth a slot and what each may cost at most, and bids that
   ceiling whatever the bid in view: in the practice matches it paid 19-21 thousand over the
   runner-up three times, and what it overpaid for its first store was missing for the second.
   Every closing price of the auction is now remembered with the store's quality. The bid is the
   price to beat in view plus a cover against last-moment bids; the cover reaches up to what
   comparable stores have closed for lately (``reference_markup`` over it), and further towards
   the ceiling only as the stores about as good run out. How much of that room is bid depends on
   the auction itself: ``late_guard`` of it where rounds close at the bid that was in view at the
   final call, all of it where comparable stores have been closing above that bid (rivals who bid
   in the last moments). What is saved stays for the other slot, whose ceiling is all the cash
   that is left.

Two settings of the strategies underneath are changed as well. The supplier premium on evidence
(E41, ``evidence_premium``) is on at 2 credits: it costs nothing where nobody contests the queues
and holds the cheap suppliers where somebody does (E45). And `gemini-carbon`'s early seed bids in
zone-parallel batches are off (``parallel_seed_share`` 0): against the round-2 OpenAI bots they
cost 46 customers a game, and on the other fields they change nothing (E47).
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from spicebot.config import parse_section, setting
from spicebot.core.model import Action, Observation, RoundInfo
from spicebot.rules.formulas import FIRST_DELIVERY_AFTER_TICKS, reservation_price
from spicebot.strategy.adaptive import _EPS, _ROLL_CANCEL_BEFORE_END
from spicebot.strategy.baseline import BaselineAgent
from spicebot.strategy.gemini_carbon import GeminiCarbonAgent, GeminiCarbonConfig

#: The strategy's name, and the older one it still answers to (also the table that takes its
#: settings from the environment, where a colon cannot be written).
NAME = "4:44_comeback"
ALIAS = "enhanced_v4"

#: Ticks of prepayment a contract cancelled one tick before its end gets back, before the penalty.
_ROLL_REFUNDED_TICKS = 2.0
#: Steps of the search for the return of a contract length (bisection on the discount factor).
_IRR_STEPS = 30
#: The middle of an interval; also the one half in the exponent of the bell curve that weighs
#: how comparable two stores are.
_HALF = 0.5


@dataclass(frozen=True, slots=True)
class EnhancedV4Config(GeminiCarbonConfig):
    growth_start: bool = setting()
    evidence_tightens: bool = setting()
    cash_risk: bool = setting()
    risk_margin_rounds: int = setting(ge=0)
    shade_to_market: bool = setting()
    late_guard: float = setting(ge=0, le=1)
    snipe_prior: float = setting(ge=0, le=1)
    reference_markup: float = setting(ge=1)
    urgent_share: float = setting(ge=0, le=1)
    price_bandwidth: float = setting(gt=0)
    price_memory: float = setting(gt=0, le=1)
    price_prior_weight: float = setting(ge=0)
    other_class_weight: float = setting(ge=0, le=1)

    @classmethod
    def from_strategy(cls, strategy: Mapping[str, Any]) -> EnhancedV4Config:
        """``[strategy.enhanced_v4]`` (the alias: environment and arena specs) over
        ``[strategy."4:44_comeback"]`` over ``[strategy.gemini-carbon]`` over
        ``[strategy.enhanced_v2]`` over ``[strategy.adaptive]`` over ``[strategy.baseline]``."""
        # The tables underneath are checked as they stand: a wrong value there must not pass just
        # because this strategy sets the same key itself (rating_weight, max_cash_share, ...).
        GeminiCarbonConfig.from_strategy(strategy)
        merged = {
            **strategy.get("baseline", {}),
            **strategy.get("adaptive", {}),
            **strategy.get("enhanced_v2", {}),
            **strategy.get("gemini-carbon", {}),
            **strategy.get("gemini_carbon", {}),
            **strategy.get(NAME, {}),
            **strategy.get(ALIAS, {}),
        }
        return parse_section(f"strategy.{NAME}", cls, merged)


class EnhancedV4Agent(GeminiCarbonAgent):
    name = NAME

    def __init__(self, cfg: EnhancedV4Config) -> None:
        super().__init__(cfg)
        self.cfg: EnhancedV4Config = cfg
        self._free_plans: dict[int, tuple[int, int]] = {}  # store id -> (price, units) with supply to spare
        self._share = 1.0  # share of each store's shortfall that this tick's cash buys
        self._v4_closed = 0
        self._v4_order: dict[int, int] = {}  # store id -> its place in the order in which rounds closed
        self._v4_in_view: dict[int, int] = {}  # store id -> the rival bid in view at its final call
        self.last_plan: dict[str, Any] = {}  # the figures behind the latest bid of `_market_bid` (for traces)

    # ------------------------------------------------------------------ 1. the cash-poor start

    def actions(self, obs: Observation) -> Any:
        self._free_plans = {}
        self._share = 1.0
        return super().actions(obs)

    def _price_plan(
        self, obs: Observation, store_id: int, pools: Any, stock: int | None, unit_cost: float
    ) -> Any:
        plan = super()._price_plan(obs, store_id, pools, stock, unit_cost)
        if stock is None and plan is not None:
            self._free_plans[store_id] = (plan[0], plan[1])
        return plan

    def _return_on_cash(self, obs: Observation, length: int, price: int, revenue: float) -> float:
        """Growth per tick of the cash a contract of ``length`` ticks ties up, when each unit it
        delivers brings ``revenue``: the rate at which its prepayment equals what comes back."""
        kept = 1.0 - obs.params.contract_cancel_penalty_percent / 100.0
        rolled = self._overhead(obs, length) < BaselineAgent._overhead(self, obs, length) - _EPS
        last = length - _ROLL_CANCEL_BEFORE_END if rolled else length
        refund = _ROLL_REFUNDED_TICKS * kept * price if rolled else 0.0
        first = FIRST_DELIVERY_AFTER_TICKS
        if last < first:
            return -1.0
        paid = float(price * length)

        def back(v: float) -> float:
            return revenue * sum(v**k for k in range(first, last + 1)) + refund * v**last

        if back(1.0) <= paid:
            return -1.0
        low, high = 0.0, 1.0
        for _ in range(_IRR_STEPS):
            mid = (low + high) * _HALF
            if back(mid) < paid:
                low = mid
            else:
                high = mid
        return 1.0 / high - 1.0

    def _duration(self, obs: Observation, units_per_tick: int = 0, budget: int = 0) -> int | None:
        self._share = 1.0
        usual = super()._duration(obs, units_per_tick, budget)
        if not self.cfg.growth_start or usual is None or units_per_tick <= 0 or not obs.suppliers:
            return usual
        longest = BaselineAgent._duration(self, obs, units_per_tick, budget)
        if longest is None:
            return usual
        price = min(s.price for s in obs.suppliers.values()) + self.cfg.queue_premium
        whole = budget // (units_per_tick * price)  # the longest contract that still pays for every unit
        if whole >= longest:
            return usual
        wanted = sum(units for _, units in self._free_plans.values())
        if wanted <= 0:
            return usual
        at_ease = (
            sum(p * units for p, units in self._free_plans.values()) / wanted
        )  # price with supply to spare
        ceiling = reservation_price(obs.params.demand_elasticity_k, obs.wholesale_mean)
        coming = 0
        for store_id in obs.my_store_ids:
            coming += self._pipeline(obs, [c for c in obs.contracts if c.store_id == store_id])

        def sells_at(units: float) -> float:
            # The demand line through (nothing, the price nobody pays) and (all wanted, the usual price).
            return ceiling - (ceiling - at_ease) * min(1.0, units / wanted)

        def growth(length: int) -> tuple[float, int]:
            units = min(units_per_tick, budget // (price * length))
            if units < self.cfg.min_order_qty:
                return -1.0, length
            revenue = (sells_at(coming + units) * (coming + units) - sells_at(coming) * coming) / units
            return self._return_on_cash(obs, length, price, revenue), length

        lengths = range(min(self.cfg.min_duration, longest), longest + 1)
        best = max(lengths, key=growth)
        if growth(best)[0] <= 0:
            return usual
        chosen = max(best, min(whole, longest))
        self._share = min(1.0, budget / (units_per_tick * price * chosen))
        return chosen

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
        if self._share < 1.0:
            qty = max(self.cfg.min_order_qty, math.floor(qty * self._share))
        return super()._order(obs, store_id, qty, duration, budget, claimed, held, share, market)

    def _pressed(self, obs: Observation, supplier_id: int) -> bool:
        """A supplier where one of our contracts lost the queue lately is contested, however much
        room it shows: several bots take the same free capacity in one tick and the dearer offers
        go first. `gemini-carbon` offered such a supplier its list price again and lost again."""
        if not self.cfg.evidence_tightens:
            return False
        lost = self._queue_lost.get(supplier_id)
        return lost is not None and 0 <= obs.tick - lost <= self.cfg.evidence_memory

    # ------------------------------------------------------------------ 2. when a first store is at risk

    def _outbidders(self, obs: Observation) -> int | None:
        """Rounds that rivals could still take from us if we bid all our cash, or ``None`` when
        the standings cannot say. A rival needs a free slot and at least our cash, once for every
        multiple of it; a team counted in the lobby that the standings do not list is assumed to
        have both."""
        rules = obs.auction
        if rules is None or len(obs.standings) <= 1:
            return None
        if not any(s.team == obs.me and s.balance == obs.balance for s in obs.standings):
            return None
        owned: dict[str, int] = {}
        for store in obs.stores.values():
            if store.owner is not None:
                owned[store.owner] = owned.get(store.owner, 0) + 1
        ours = max(1, obs.balance)
        count = 0
        for s in obs.standings:
            slots = rules.max_stores_per_team - owned.get(s.team, 0)
            if s.team != obs.me and slots > 0 and s.balance >= ours:
                count += min(slots, s.balance // ours)
        return count + max(0, obs.team_count - len(obs.standings))

    def _first_store_at_risk(self, obs: Observation) -> bool:
        # Rounds open together give one decisive bid between them, so there the rounds still to
        # come are not that many chances: the adaptive strategy's rule stays.
        if not self.cfg.cash_risk or len(obs.open_rounds) > 1:
            return super()._first_store_at_risk(obs)
        if obs.auction is None or obs.my_store_ids:
            return False
        to_come = len(obs.stores) - obs.rounds_closed - len(obs.open_rounds)
        if to_come < self.cfg.safety_rounds:
            return True
        outbidders = self._outbidders(obs)
        if outbidders is None:
            return super()._first_store_at_risk(obs)
        return to_come - outbidders < self.cfg.risk_margin_rounds

    # ------------------------------------------------------------------ 3. the bid this auction asks for

    @staticmethod
    def _plain_quality(obs: Observation, store_id: int) -> float:
        """Customers of a store if every store of its zones had an owner: what stores are compared by."""
        store = obs.stores.get(store_id)
        if store is None:
            return 0.0
        return sum(
            obs.zones[z].population / max(1, len(obs.zones[z].store_ids))
            for z in store.zone_ids or ()
            if z in obs.zones
        )

    def _note_closed(self, obs: Observation) -> None:
        """Remember in which order the rounds closed. Prices and owners are read again on every
        call: the live bot learns who owns a store a moment after its round has closed."""
        if obs.rounds_closed < self._v4_closed:  # a new auction
            self._v4_order, self._v4_in_view = {}, {}
        self._v4_closed = obs.rounds_closed
        for sid in sorted(set(obs.auctioned_store_ids) - set(self._v4_order)):
            self._v4_order[sid] = len(self._v4_order) + 1

    def _comparable(self, obs: Observation, store_id: int) -> list[tuple[float, int, int]]:
        """(weight, closing price, store) of the closed rounds, by how much each says about this store.
        A store nobody bought counts at 0; one of ours does not count (what we paid says little
        about what rivals pay), nor does one with an owner and no price on record."""
        store = obs.stores[store_id]
        quality = self._plain_quality(obs, store_id)
        zones = len(store.zone_ids or ())
        now = len(self._v4_order)
        out = []
        for sid, noted in self._v4_order.items():
            other = obs.stores.get(sid)
            if other is None or not other.zone_ids or other.owner == obs.me:
                continue
            price = obs.closing_prices.get(sid, 0)
            if price <= 0 and other.owner is not None:
                continue
            other_quality = self._plain_quality(obs, sid)
            apart = (other_quality - quality) / (self.cfg.price_bandwidth * max(1.0, quality, other_quality))
            weight = self.cfg.price_memory ** (now - noted) * math.exp(-_HALF * apart * apart)
            if len(other.zone_ids) != zones:
                weight *= self.cfg.other_class_weight
            out.append((weight, price, sid))
        return out

    def _prior_rate(self, obs: Observation) -> float:
        """Credits per customer before any round has closed: as many of the best stores as a team
        may own, for all the cash."""
        assert obs.auction is not None
        slots = obs.auction.max_stores_per_team
        best = sorted((self._plain_quality(obs, sid) for sid in obs.stores), reverse=True)[:slots]
        total = sum(best)
        cash = obs.auction.starting_balance * (1.0 - slots * self.cfg.seed_share)
        return cash / total if total > 0 else 0.0

    def _expected_price(self, obs: Observation, store_id: int, prior_rate: float) -> float:
        """What the store is expected to close at, judged by comparable stores of this auction."""
        prior = prior_rate * self._plain_quality(obs, store_id)
        top = self.cfg.price_prior_weight * prior
        bottom = self.cfg.price_prior_weight
        for weight, price, _ in self._comparable(obs, store_id):
            top += weight * price
            bottom += weight
        return top / bottom if bottom > 0 else prior

    def _late_jumps(self, obs: Observation, store_id: int) -> float:
        """How often comparable stores of this auction closed above the bid that was in view at
        their final call, from 0 to 1: where rivals bid in the last moments, the bid in view says
        little and the cover has to be the whole of it."""
        top = self.cfg.price_prior_weight * self.cfg.snipe_prior
        bottom = self.cfg.price_prior_weight
        for weight, price, sid in self._comparable(obs, store_id):
            seen = self._v4_in_view.get(sid)
            if seen is None:
                continue  # we were not at its final call
            top += weight * (1.0 if price > math.ceil(self.cfg.visible_markup * seen) else 0.0)
            bottom += weight
        return top / bottom if bottom > 0 else self.cfg.snipe_prior

    def _market_bid(self, obs: Observation, rnd: RoundInfo, store_id: int, free: int) -> int | None:
        """`enhanced_v2`'s choice of stores and its ceiling, but the bid is what this auction says
        the store takes: the price to beat in view, plus a cover against last-moment bids that
        grows to the whole ceiling as the stores about as good run out, and never above what
        comparable stores have closed for unless the bid in view or the lack of alternatives
        demands it. What is saved stays for the other slot."""
        cfg = self.cfg
        rules = obs.auction
        assert rules is not None
        self.last_plan = {}
        entries = self._entries(obs)
        value = self._adds(obs, store_id, entries)
        if value <= 0:
            return None
        future = sorted(
            (
                self._adds(obs, sid, entries)
                for sid, s in obs.stores.items()
                if sid != store_id and s.owner is None and sid not in obs.auctioned_store_ids and s.zone_ids
            ),
            reverse=True,
        )
        fallback = future[free] if len(future) > free else 0.0
        if not (value >= cfg.similar * fallback or len(future) < free):
            return super()._single_bid(obs, rnd, store_id, free)  # the bargain rule, or nothing
        limit, alike = self._ceiling(obs, value, future, free)
        worth = self._worth(obs, rnd)
        if worth is not None:
            limit = min(limit, worth)
        rival_leads = rnd.leader not in (None, obs.me) and rnd.high_bid > 0
        visible = rnd.high_bid if rival_leads else 0
        reference = self._expected_price(obs, store_id, self._prior_rate(obs))
        step = max(1, round(cfg.raise_fraction * max(reference, visible)))
        need = max(rules.min_bid, visible + step, math.ceil(cfg.visible_markup * visible))
        jumps = 0.0
        if need >= limit:
            amount = limit
        else:
            urgency = 1.0 - min(1.0, alike / cfg.plenty)
            usual = min(limit, max(need, math.ceil(cfg.reference_markup * reference)))
            # In the last rounds of the auction a slot still free has nowhere else to go: there
            # the cap rises all the way to the ceiling, as `enhanced_v2` bids.
            to_come = len(obs.stores) - obs.rounds_closed - len(obs.open_rounds)
            reach = 1.0 if to_come < cfg.safety_rounds else cfg.urgent_share
            cap = usual + (limit - usual) * reach * urgency
            jumps = self._late_jumps(obs, store_id)
            cover = cfg.late_guard + (1.0 - cfg.late_guard) * max(urgency, jumps)
            amount = math.floor(need + cover * (cap - need))
        self.last_plan = {
            "value": round(value, 1),
            "need": need,
            "reference": round(reference),
            "limit": limit,
            "alike": alike,
            "jumps": round(jumps, 2),
            "amount": amount,
            "free": free,
        }
        amount = self._within_rival_cash(obs, int(min(amount, rules.max_bid, obs.balance)))
        if amount < rules.min_bid or amount <= rnd.high_bid:
            return None
        return amount

    def _single_bid(self, obs: Observation, rnd: RoundInfo, store_id: int, free: int) -> int | None:
        if not self.cfg.shade_to_market:
            return super()._single_bid(obs, rnd, store_id, free)
        self._note_closed(obs)
        # Called at the final call of every round while a slot is free: what is in view now is
        # compared with the closing price once the round is over (`_late_jumps`).
        self._v4_in_view[store_id] = rnd.high_bid if rnd.leader not in (None, obs.me) else 0
        return self._market_bid(obs, rnd, store_id, free)
