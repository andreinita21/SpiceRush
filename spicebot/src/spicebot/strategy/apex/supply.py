"""apex_predator, module ``supply``: supplier contracts decided from the contract rules.

The derivations, the measurements and what did not work are in docs/apex/supply.md. In short, with
``c`` the price of one tick of a contract (offer x units), ``D`` its length and ``kept`` the share
of an unused tick that a cancellation gives back (0.8 with the documented 20% penalty):

* A contract pays ``D`` ticks and delivers ``D - 1`` times. Ended one tick before its end it costs
  ``(D - 2 kept) c`` for ``D - 2`` deliveries (the base's roll). Every paid tick that does not
  deliver costs ``(1 - kept) c`` if the contract is cancelled later and ``c`` if it is left to run
  out; a contract cancelled while it is still queued loses ``(1 - kept) D c`` whenever that is done.
* So a queued contract that is cancelled after two ticks (the base) throws away a fifth of its
  whole price for nothing: the same loss is the worst that waiting can bring, and a contract that
  activates ``k`` ticks late and is ended one tick before its end has wasted only
  ``(1 - kept) k c``. ``supply_queue_wait`` lets it wait; with ``supply_hazard_wait`` a request
  that missed its first queue step waits one more tick while ``h (L - 2) (pen + (f - o) / o)``
  exceeds ``(1 - h) m``: ``h`` the learned chance per step that a waiting request of ours is
  served there, ``L`` the ticks it has left, ``f`` the alternative price, ``m`` the margin its
  missing units lose.
* An ACTIVE contract is never displaced, and capacity that is cancelled goes to the queue before
  anybody sees it free. A contract at a full supplier is therefore renewed at that supplier by
  cancelling it and signing its successor in the same decision (``supply_swap_roll``): only
  requests already queued there can take the slot, the price per delivered unit is the roll's, and
  the slice misses one delivery per cycle. The base's roll orders the successor two ticks early,
  which at a full supplier sends it to a dearer one and shows the cheap capacity to everybody.
* A premium buys priority in one supplier's queue and nothing else. It is paid only where that
  queue has shown that list price loses (``supply_learned_premium``), starting from a prior (the
  suppliers the market cannot do without, judged by price tier with ``supply_tier_prior``), and
  never above what the capacity is worth: the list price of the next dearer supplier that has room.
  With ``supply_saving_offer`` the offer is the one of largest expected saving over that
  alternative, from the learned chance that each offer misses the first queue step (a
  ``QueueBook`` per supplier) and the hazard of the later steps; where no offer is expected to
  save anything nothing is ordered (so copies of this bot stop bidding each other up at the value).
* The queue skips a request that does not fit, so at a contested supplier an order is split into
  pieces of about ``supply_piece_units`` (``supply_split_orders``): what fits gets in.
* Units bought dear may get a request that waits in the queue of a full cheaper supplier
  (``supply_standing_orders``); it is not counted as supply until it has capacity.
* When cash cannot buy every store's shortfall, each store's orders get the share of the budget
  that its shortfall is of the total (``supply_fair_split``): all stores then clear at about the
  same price, where the next unit earns as much in each. The base hands the budget to the stores
  in turn and leaves the last ones empty (``enhanced_v4``'s ``growth_start`` shares it the same way).
* Short of capital, the contract length that earns most per tick is the one whose steady regime
  the capital can carry: ``q = K / (price x tied(D))`` units, each earning the price that clears
  ``q`` less ``price x overhead(D)`` (``supply_growth_duration``). The base values every unit at
  the reservation price and so buys as many units as it can for the shortest length.

Every behaviour has a switch in ``[strategy.apex_predator]``; with all of them off, and whenever
something this module needs is missing, the decision is the one of ``enhanced_v3``.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from spicebot.api.contract import PHASE_PLAYING
from spicebot.core.model import Action, ContractInfo, Observation, SubmitContract, SupplierInfo
from spicebot.rules.formulas import FIRST_DELIVERY_AFTER_TICKS, reservation_price
from spicebot.strategy.baseline import BaselineAgent
from spicebot.strategy.forecast import zone_pools

#: A contract signed in the decision after tick T goes through its first queue step at tick T + 1.
_FIRST_QUEUE_STEP_AFTER_TICKS = 1
#: How a contract fared at its first queue step is read this many ticks after it was signed, like
#: the base's evidence: the live bot's view of its contracts may be one tick behind the tick.
_JUDGED_AFTER_TICKS = FIRST_DELIVERY_AFTER_TICKS
#: A contract is renewed or ended this many ticks before its end tick (the base's roll does the same).
_END_BEFORE_TICKS = 1
#: The shortest contract that still delivers when it is ended one tick before its end tick.
SHORTEST_ROLLED_DURATION = FIRST_DELIVERY_AFTER_TICKS + _END_BEFORE_TICKS
#: The price the units of a store are valued at when weighing a premium or a wait: half the
#: reservation price, where revenue is largest (the real leaders settle at 27-32 on Sunday40, R/2 = 31).
_RETAIL_SHARE_OF_RESERVATION = 0.5
#: A request that has missed its first queue step can be served at the earliest at the next one.
_STEPS_AFTER_A_MISS = 1
#: Bisection halves the interval.
_HALF = 0.5
#: Bisection steps for the rate of return of one contract (2^-30 of the discount factor: exact enough).
_IRR_STEPS = 30
#: An order is split only if it makes at least this many pieces (one piece is the order itself).
_FEWEST_PIECES = 2
#: The switches of this module; with all of them off it does not touch a decision.
_SWITCHES = (
    "supply_learned_premium",
    "supply_saving_offer",
    "supply_hazard_wait",
    "supply_tier_prior",
    "supply_split_orders",
    "supply_fair_split",
    "supply_swap_roll",
    "supply_queue_wait",
    "supply_growth_duration",
    "supply_standing_orders",
)
#: Switches that choose between two forms of a behaviour above (they do nothing alone); off by default.
_VARIANTS = ("supply_growth_irr",)


@dataclass(slots=True)
class QueueBook:
    """How requests of ours fared at one supplier's first queue step, by credits over list price
    (index = premium). Counts fade (``supply_memory``) so that what was learned long ago weighs less.
    A miss at a premium is a miss at every lower one; a request served at a premium would have been
    served at every higher one, and at every premium if room was left over behind it."""

    served: list[float]
    missed: list[float]

    @classmethod
    def empty(cls, levels: int) -> QueueBook:
        return cls([0.0] * levels, [0.0] * levels)

    def record(self, premium: int, served: bool, *, spare: bool, memory: float) -> None:
        top = len(self.served) - 1
        premium = max(0, min(top, premium))
        for i in range(top + 1):
            self.served[i] *= memory
            self.missed[i] *= memory
        if served:
            for i in range(0 if spare else premium, top + 1):
                self.served[i] += 1.0
        else:
            for i in range(premium + 1):
                self.missed[i] += 1.0


@dataclass(slots=True)
class SupplyKnowledge:
    """What one game teaches about the suppliers. Kept apart from the rest of the state because it
    is what would be worth carrying to the next round on the same map (nothing carries it yet)."""

    #: supplier id -> premium over list price that an order into visible room offers there
    premium: dict[int, int] = field(default_factory=dict)
    #: supplier id -> premium of a renewal at that supplier
    swap_premium: dict[int, int] = field(default_factory=dict)
    #: supplier id -> first tick the supplier was seen without any room
    full_since: dict[int, int] = field(default_factory=dict)
    #: supplier id -> queues lost there (orders that did not activate at their first queue step)
    lost: dict[int, int] = field(default_factory=dict)
    #: supplier id -> orders that activated at their first queue step
    won: dict[int, int] = field(default_factory=dict)
    #: supplier id -> orders in a row that activated with room to spare behind them
    spare: dict[int, int] = field(default_factory=dict)
    #: supplier id -> contracts renewed in place, and how many of the successors lost the slot
    renewed: dict[int, int] = field(default_factory=dict)
    renewals_lost: dict[int, int] = field(default_factory=dict)
    #: supplier id -> standing requests that got capacity, and that were given up in the queue
    stood: dict[int, int] = field(default_factory=dict)
    stood_in_vain: dict[int, int] = field(default_factory=dict)
    #: supplier id -> first queue steps of fresh orders, and of renewals in place, by premium
    book: dict[int, QueueBook] = field(default_factory=dict)
    renew_book: dict[int, QueueBook] = field(default_factory=dict)
    #: (supplier id, premium) -> queue steps waited (after a missed first one) and how many of them
    #: served the request: behind rivals who pay more, a list-price request waits longer than one at +2
    waited_steps: dict[tuple[int, int], float] = field(default_factory=dict)
    waited_served: dict[tuple[int, int], float] = field(default_factory=dict)


@dataclass(slots=True)
class _Swap:
    """A contract cancelled in this decision so that its successor is signed at the same supplier."""

    contract: ContractInfo
    offer: int
    units: int
    placed: bool = False


class SupplyMixin:
    """The supply decisions of ``apex_predator``; ``self.cfg`` is an ``ApexPredatorConfig``."""

    def __init__(self, cfg: Any) -> None:
        super().__init__(cfg)  # type: ignore[call-arg]
        self._supply_errors = 0  # decisions this module gave up on (the base decided instead)
        self._supply_bypass = False
        self._supply_new_game()

    def _supply_new_game(self) -> None:
        self._supply_tick = -1
        self._supply_known = SupplyKnowledge()
        self._supply_seen: set[int] = set()  # live contracts this module has looked at
        self._supply_judged: set[int] = set()  # contracts whose first queue step has been read
        self._supply_renewal_ids: set[int] = set()  # contracts that are successors signed in place
        #: (supplier, store, units, end tick) of renewals signed and not yet seen as contracts
        self._supply_renewals: set[tuple[int, int, int, int]] = set()
        self._supply_plan: dict[int, bool] = {}  # contract id -> renewed at its own supplier
        #: (supplier, store, units, end tick) of standing requests signed and not yet seen as contracts
        self._supply_stand_new: set[tuple[int, int, int, int]] = set()
        self._supply_standing: dict[int, int] = {}  # queued standing request -> its supplier
        self._supply_swaps: list[_Swap] = []  # of the decision in progress
        self._supply_fed: set[int] = set()  # requests of ours that a renewal of this decision hands its slot to
        self._supply_waiting: set[int] = set()  # queued contracts that wait instead of being cancelled
        self._supply_tied_memo: dict[tuple[int, bool], float] = {}
        #: requests of ours that missed their first queue step: contract id -> (supplier, premium, signed, last tick seen queued)
        self._supply_queue_track: dict[int, tuple[int, int, int, int]] = {}
        self._supply_contested: frozenset[int] = frozenset()  # suppliers of a contested price tier (this decision)
        #: (tick, units per tick, budget) of the last length asked for: all stores' shortfalls this decision
        self._supply_round: tuple[int, int, int] | None = None

    # ------------------------------------------------------------------ the decision

    def actions(self, obs: Observation) -> Sequence[Action]:
        cfg = self.cfg  # type: ignore[attr-defined]
        if obs.phase != PHASE_PLAYING or not any(getattr(cfg, name) for name in _SWITCHES):
            return super().actions(obs)  # type: ignore[misc]
        if obs.tick < self._supply_tick:  # a new game with the same agent object
            self._supply_new_game()
        self._supply_tick = obs.tick
        self._supply_swaps = []
        self._supply_fed = set()
        try:
            self._supply_observe(obs)
            return super().actions(obs)  # type: ignore[misc]
        except Exception:  # whatever went wrong here, the base still has to trade
            self._supply_errors += 1
            self._supply_bypass = True
            self._supply_swaps = []
            try:
                return super().actions(obs)  # type: ignore[misc]
            finally:
                self._supply_bypass = False

    def _supply_on(self, switch: str) -> bool:
        return not self._supply_bypass and bool(getattr(self.cfg, switch))  # type: ignore[attr-defined]

    # ------------------------------------------------------------------ what the suppliers show

    def _supply_observe(self, obs: Observation) -> None:
        """Read the tick that has just been played: which suppliers are full, how our orders fared
        in their queues, and which queued contracts are worth keeping in line."""
        cfg = self.cfg  # type: ignore[attr-defined]
        known = self._supply_known
        for sup in obs.suppliers.values():
            if sup.free <= 0:
                known.full_since.setdefault(sup.id, obs.tick)
        by_id = {c.id: c for c in obs.contracts}
        self._supply_seen &= by_id.keys()
        self._supply_judged &= by_id.keys()
        self._supply_renewal_ids &= by_id.keys()
        self._supply_plan = {cid: plan for cid, plan in self._supply_plan.items() if cid in by_id}

        for c in sorted(obs.contracts, key=lambda c: c.id):
            signed = c.end_tick - c.duration
            if c.id not in self._supply_seen:
                self._supply_seen.add(c.id)
                key = (c.supplier_id, c.store_id, c.qty, c.end_tick)
                if key in self._supply_stand_new:
                    self._supply_standing[c.id] = c.supplier_id
                    self._supply_judged.add(c.id)  # in line, as meant: never a lost race
                elif key in self._supply_renewals:
                    self._supply_renewal_ids.add(c.id)
            if c.id in self._supply_judged or obs.tick < signed + _JUDGED_AFTER_TICKS:
                continue
            self._supply_judged.add(c.id)
            sup = obs.suppliers.get(c.supplier_id)
            if sup is None:
                continue
            renewal = c.id in self._supply_renewal_ids
            book = known.swap_premium if renewal else known.premium
            on_time = c.start_tick is not None and c.start_tick <= signed + _FIRST_QUEUE_STEP_AFTER_TICKS
            books = known.renew_book if renewal else known.book
            queue_book = books.get(sup.id)
            if queue_book is None:
                queue_book = books[sup.id] = QueueBook.empty(cfg.supply_premium_max + 1)
            queue_book.record(c.price - sup.price, on_time, spare=not renewal and sup.free >= c.qty,
                              memory=cfg.supply_memory)
            level = self._supply_level(c.price - sup.price)
            if not on_time and c.start_tick is None:
                self._supply_queue_track[c.id] = (sup.id, level, signed, obs.tick)
            elif not on_time and c.start_tick is not None:
                self._supply_count_wait((sup.id, level), c.start_tick - signed - _FIRST_QUEUE_STEP_AFTER_TICKS, served=True)
            if not on_time:
                # Somebody with a better offer, or an older request at the same offer, took the room.
                known.lost[sup.id] = known.lost.get(sup.id, 0) + 1
                if renewal:
                    known.renewals_lost[sup.id] = known.renewals_lost.get(sup.id, 0) + 1
                start = cfg.supply_swap_premium if renewal else 0
                book[sup.id] = min(cfg.supply_premium_max, book.get(sup.id, start) + cfg.supply_premium_step)
                known.spare.pop(sup.id, None)
            else:
                known.won[sup.id] = known.won.get(sup.id, 0) + 1
                if not renewal and sup.free >= c.qty:
                    # Room for the same order again after it activated: nobody was left waiting
                    # behind us, so a premium bought nothing. Seen often enough, it comes down.
                    known.spare[sup.id] = known.spare.get(sup.id, 0) + 1
                    if known.spare[sup.id] >= cfg.supply_premium_patience and book.get(sup.id, 0) > 0:
                        book[sup.id] -= 1
                        known.spare[sup.id] = 0
        # Requests that missed their first step: each later step they waited, and whether it served them.
        for cid, (sup_id, level, signed, last) in list(self._supply_queue_track.items()):
            c = by_id.get(cid)
            if c is not None and not c.active:
                self._supply_queue_track[cid] = (sup_id, level, signed, obs.tick)
                continue
            del self._supply_queue_track[cid]
            if c is not None and c.start_tick is not None:
                self._supply_count_wait((sup_id, level), c.start_tick - signed - _FIRST_QUEUE_STEP_AFTER_TICKS, served=True)
            else:  # given up (by us) or expired in the queue
                self._supply_count_wait((sup_id, level), last - signed - _FIRST_QUEUE_STEP_AFTER_TICKS, served=False)
        self._supply_renewals = {r for r in self._supply_renewals if r[3] > obs.tick}
        self._supply_stand_new = {r for r in self._supply_stand_new if r[3] > obs.tick}

        for cid, sup_id in list(self._supply_standing.items()):
            standing = by_id.get(cid)
            if standing is not None and not standing.active:
                continue
            del self._supply_standing[cid]
            book = known.stood if standing is not None else known.stood_in_vain
            book[sup_id] = book.get(sup_id, 0) + 1

        self._supply_waiting = set()
        if not (cfg.supply_queue_wait or self._supply_standing):
            return
        allowance = cfg.supply_wait_cash_share * obs.balance
        for c in sorted(obs.contracts, key=lambda c: (c.id not in self._supply_standing, c.id)):
            if c.active or (not cfg.supply_hazard_wait and c.end_tick - obs.tick < cfg.supply_wait_min_left):
                continue
            if c.id not in self._supply_standing:
                if not cfg.supply_queue_wait:
                    continue
                if cfg.supply_hazard_wait:
                    if not self._supply_worth_waiting(obs, c):
                        continue  # the base's patience runs from here
                elif obs.tick - (c.end_tick - c.duration) > cfg.supply_wait_ticks:
                    continue  # waited long enough: the base's patience runs from here
            locked = c.price * c.qty * c.duration
            if locked > allowance:
                continue
            allowance -= locked
            self._supply_waiting.add(c.id)
            # The base cancels a queued contract once this clock has run for queue_patience_ticks.
            self._queued_since[c.id] = obs.tick  # type: ignore[attr-defined]

    def _supply_level(self, premium: int) -> int:
        return max(0, min(self.cfg.supply_premium_max, premium))  # type: ignore[attr-defined]

    def _supply_count_wait(self, key: tuple[int, int], steps: int, *, served: bool) -> None:
        """``steps`` queue steps waited after a missed first one by a request at (supplier,
        premium) ``key``; the last of them served it if ``served``. Fades like the queue books."""
        if steps <= 0:
            return
        known = self._supply_known
        memory = self.cfg.supply_memory  # type: ignore[attr-defined]
        known.waited_steps[key] = known.waited_steps.get(key, 0.0) * memory + steps
        known.waited_served[key] = known.waited_served.get(key, 0.0) * memory + (1.0 if served else 0.0)

    def _supply_hazard(self, sup_id: int, premium: int) -> float:
        """Chance per queue step that a request of ours at list + ``premium`` that missed its first
        step is served at a later one."""
        cfg = self.cfg  # type: ignore[attr-defined]
        known = self._supply_known
        key = (sup_id, self._supply_level(premium))
        weight = cfg.supply_prior_weight
        steps = known.waited_steps.get(key, 0.0)
        return (known.waited_served.get(key, 0.0) + cfg.supply_prior_hazard * weight) / (steps + weight)

    def _supply_retail(self, obs: Observation) -> float:
        return _RETAIL_SHARE_OF_RESERVATION * reservation_price(obs.params.demand_elasticity_k, obs.wholesale_mean)

    def _supply_penalty(self, obs: Observation) -> float:
        return obs.params.contract_cancel_penalty_percent / 100.0

    def _supply_alternative(self, obs: Observation, sup: SupplierInfo, units: int, claimed: dict[int, int]) -> float:
        """What the units cost if this supplier does not serve them: the list price of the cheapest
        dearer supplier with room for them, or (none has room) the price they would have sold at."""
        dearer = [s.price for s in obs.suppliers.values()
                  if s.price > sup.price and s.free - claimed.get(s.id, 0) >= units]
        return float(min(dearer)) if dearer else max(float(sup.price), self._supply_retail(obs))

    def _supply_worth_waiting(self, obs: Observation, c: ContractInfo) -> bool:
        """One more tick in line for a request that missed its first queue step pays when the chance
        ``h`` that the next step serves it, times what being served then saves over the ``L - 2``
        deliveries left (the refund of the waited ticks and the gap to the alternative supplier),
        beats the margin its units lose meanwhile: ``h (L - 2) (pen + (f - o) / o) > (1 - h) m``."""
        sup = obs.suppliers.get(c.supplier_id)
        if sup is None or c.price <= 0:
            return False
        if obs.tick < c.end_tick - c.duration + _JUDGED_AFTER_TICKS:
            return True  # its first queue step is not judged yet: the base's patience would cut it short
        left = c.end_tick - obs.tick - FIRST_DELIVERY_AFTER_TICKS
        if left <= 0:
            return False
        h = self._supply_hazard(sup.id, c.price - sup.price)
        offer = float(c.price)
        f = self._supply_alternative(obs, sup, c.qty, {})
        margin = max(0.0, self._supply_retail(obs) / offer - 1.0)
        return h * left * (self._supply_penalty(obs) + max(0.0, f - offer) / offer) > (1.0 - h) * margin

    def _supply_miss(self, sup_id: int, premium: int, *, renewal: bool) -> float:
        """Chance that a request at list price + ``premium`` misses its first queue step here."""
        cfg = self.cfg  # type: ignore[attr-defined]
        known = self._supply_known
        book = (known.renew_book if renewal else known.book).get(sup_id)
        prior = 0.0
        if sup_id in self._supply_contested:
            prior = cfg.supply_prior_miss * cfg.supply_prior_miss_decay ** premium
        weight = cfg.supply_prior_weight
        if book is None or premium >= len(book.served):
            return prior
        served, missed = book.served[premium], book.missed[premium]
        return (missed + prior * weight) / (missed + served + weight)

    def _supply_deliveries(self, duration: int) -> int:
        cfg = self.cfg  # type: ignore[attr-defined]
        rolled = bool(cfg.roll_contracts) and duration >= cfg.min_roll_duration
        return duration - FIRST_DELIVERY_AFTER_TICKS + 1 - (_END_BEFORE_TICKS if rolled else 0)

    def _supply_best_offer(
        self, obs: Observation, sup: SupplierInfo, units: int, duration: int, claimed: dict[int, int],
        *, renewal: bool,
    ) -> int | None:
        """The offer at ``sup`` with the largest expected saving per unit over the alternative ``f``,
        or ``None`` when no offer saves anything (then nothing is ordered there). With ``n``
        deliveries, a miss chance ``miss_d`` at list + ``d``, the hazard ``h`` of the later steps
        (``w = min(1/h, D - 3)`` steps waited, ``never = (1 - h)^(D - 4)``) and the margin ``m`` a
        missing unit loses: ``(1 - miss_d)(f - o) n + miss_d [(1 - never)((f - o)(n - w) - w (pen + m) o)
        - never pen D o]``. A premium is paid on every tick and buys only the wait it avoids."""
        cfg = self.cfg  # type: ignore[attr-defined]
        f = self._supply_alternative(obs, sup, units, claimed)
        top = max(0, min(cfg.supply_premium_max, math.floor(f) - cfg.supply_value_margin - sup.price))
        n = self._supply_deliveries(duration)
        if n <= 0:
            return None
        pen = self._supply_penalty(obs)
        retail = self._supply_retail(obs)
        # Served after ``w`` more steps, a request still delivers ``D - 3 - w`` times (rolled): it
        # can wait at most ``D - 3`` steps, of which the first after the miss is its first chance.
        longest_wait = float(max(0, duration - SHORTEST_ROLLED_DURATION))
        best: tuple[float, int] | None = None
        for d in range(top + 1):
            offer = sup.price + d
            miss = self._supply_miss(sup.id, d, renewal=renewal)
            h = self._supply_hazard(sup.id, d)
            waited = min(1.0 / h, longest_wait) if h > 0 else longest_wait
            never = (1.0 - h) ** max(0, duration - SHORTEST_ROLLED_DURATION - _STEPS_AFTER_A_MISS)
            margin = max(0.0, retail - offer)
            late = (f - offer) * max(0.0, n - waited) - waited * (pen * offer + margin)
            saving = (1.0 - miss) * (f - offer) * n + miss * ((1.0 - never) * late - never * pen * duration * offer)
            if best is None or saving > best[0]:
                best = (saving, offer)
        if best is None or best[0] <= 0:
            return None
        return best[1]

    # ------------------------------------------------------------------ which supplier, what offer

    def _supply_ladder_of(self, obs: Observation) -> list[SupplierInfo]:
        return sorted(obs.suppliers.values(), key=lambda s: (s.price, s.id))

    def _supply_set_priors(self, obs: Observation, market: int) -> None:
        """The premium before a supplier's queue has taught us anything: ``supply_premium_start``
        at the suppliers the market cannot do without (everything up to and including them, cheapest
        first, is less than the market buys), nothing at the others, which will have room."""
        cfg = self.cfg  # type: ignore[attr-defined]
        known = self._supply_known
        contested: set[int] = set()
        if cfg.supply_tier_prior:
            # By price tier: a supplier is needed when all the capacity at its price or less is.
            tiers: dict[int, int] = {}
            for sup in obs.suppliers.values():
                tiers[sup.price] = tiers.get(sup.price, 0) + sup.capacity
            through = 0
            for price in sorted(tiers):
                through += tiers[price]
                if through <= market * cfg.supply_prior_factor:
                    contested.update(s.id for s in obs.suppliers.values() if s.price == price)
        else:
            through = 0
            for sup in self._supply_ladder_of(obs):
                through += sup.capacity
                if through <= market * cfg.supply_prior_factor:
                    contested.add(sup.id)
        self._supply_contested = frozenset(contested)
        for sup in obs.suppliers.values():
            known.premium.setdefault(sup.id, cfg.supply_premium_start if sup.id in contested else 0)

    def _supply_offer(
        self, obs: Observation, sup: SupplierInfo, units: int, claimed: dict[int, int], *, renewal: bool,
        duration: int,
    ) -> int | None:
        """The offer at ``sup``, or ``None`` if nothing should be ordered there. With
        ``supply_saving_offer`` the offer of largest expected saving; otherwise list price plus the
        premium this supplier's queue has asked for so far, kept under what the capacity is worth:
        ``supply_value_margin`` below the list price of the cheapest dearer supplier that has room
        for the same units now."""
        cfg = self.cfg  # type: ignore[attr-defined]
        if cfg.supply_saving_offer:
            return self._supply_best_offer(obs, sup, units, duration, claimed, renewal=renewal)
        known = self._supply_known
        if renewal:
            premium = known.swap_premium.get(sup.id, cfg.supply_swap_premium)
        else:
            premium = known.premium.get(sup.id, 0)
        if premium <= 0:
            return sup.price
        dearer = [
            s.price
            for s in obs.suppliers.values()
            if s.price > sup.price and s.free - claimed.get(s.id, 0) >= units
        ]
        offer = sup.price + premium
        if dearer:
            offer = min(offer, min(dearer) - cfg.supply_value_margin)
        return max(sup.price, offer)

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
        if self._supply_bypass:
            return super()._order(obs, store_id, qty, duration, budget, claimed, held, share, market)  # type: ignore[misc]
        cfg = self.cfg  # type: ignore[attr-defined]
        orders: list[Action] = []
        spent = 0
        left = qty
        # First the successors of the contracts ended in this decision, each at its own supplier:
        # the capacity they free is not in ``obs`` and nobody else can see it either.
        for swap in self._supply_swaps:
            old = swap.contract
            if swap.placed or old.store_id != store_id:
                continue
            swap.placed = True
            units = min(swap.units, left)
            if swap.offer > 0:
                units = min(units, (budget - spent) // (swap.offer * duration))
            if units < cfg.min_order_qty:
                continue
            order = SubmitContract(old.supplier_id, store_id, units, swap.offer, duration)
            orders.append(order)
            self._supply_renewals.add((old.supplier_id, store_id, units, obs.tick + duration))
            spent += order.cost
            left -= units
        if cfg.supply_fair_split:
            budget = spent + self._supply_store_allowance(obs, qty, duration, budget - spent, spent)
        if not cfg.supply_learned_premium:
            more, cost = super()._order(  # type: ignore[misc]
                obs, store_id, left, duration, budget - spent, claimed, held, share, market
            )
            return [*orders, *more], spent + cost
        # The rest goes to the suppliers with room, cheapest offer first.
        self._supply_set_priors(obs, market)
        offers = {s.id: self._supply_offer(obs, s, cfg.min_order_qty, claimed, renewal=False, duration=duration)
                  for s in obs.suppliers.values()}
        stand = self._supply_stand_at(obs, claimed, duration) if cfg.supply_standing_orders else None
        ladder = [s for s in obs.suppliers.values() if offers[s.id] is not None]
        for sup in sorted(ladder, key=lambda s: (offers[s.id], s.price, s.id)):
            if left < cfg.min_order_qty:
                break
            room = sup.free - claimed.get(sup.id, 0)
            fair = math.floor(sup.capacity * share * cfg.supply_share_factor) - held.get(sup.id, 0)
            chunk = min(left, room, fair)
            offer = None
            if chunk >= cfg.min_order_qty:
                offer = self._supply_offer(obs, sup, chunk, claimed, renewal=False, duration=duration)
            if offer is not None:
                length = duration
                if stand is not None and offer >= stand[1] + cfg.supply_standing_gain:
                    # Capacity that a request waiting in line may soon replace is bought for a short time.
                    length = min(duration, max(cfg.min_duration, cfg.supply_dear_duration))
                if offer > 0:
                    chunk = min(chunk, (budget - spent) // (offer * length))
                if chunk >= cfg.min_order_qty:
                    for size in self._supply_pieces(obs, sup, chunk):
                        order = SubmitContract(sup.id, store_id, size, offer, length)
                        orders.append(order)
                        spent += order.cost
                    claimed[sup.id] = claimed.get(sup.id, 0) + chunk
                    held[sup.id] = held.get(sup.id, 0) + chunk
                    left -= chunk
            if cfg.supply_standing_orders and left >= cfg.min_order_qty:
                # What is still needed goes to a dearer supplier: this one, now without room, is
                # where a request can wait (if nothing cheaper is).
                found = self._supply_stand_offer(obs, sup, claimed, duration)
                if found is not None and (stand is None or found < stand[1]):
                    stand = (sup, found)
        if stand is not None:
            request = self._supply_stand(obs, store_id, stand, orders, duration, budget - spent)
            if request is not None:
                orders.append(request)
                spent += request.cost
        return orders, spent

    def _supply_pieces(self, obs: Observation, sup: SupplierInfo, units: int) -> list[int]:
        """``units`` split into pieces of about ``supply_piece_units`` at a supplier of a contested
        tier: a request activates only if all of it fits and the queue skips what does not, so with
        less room left than the order a single contract gets nothing and pieces get what fits (real
        matches: 1-5 units served at once at list price 87-97% of the time, 13-20 units 50-66%).
        Never once many contracts are live or much of the game's contract allowance is spent."""
        cfg = self.cfg  # type: ignore[attr-defined]
        if (
            not cfg.supply_split_orders
            or sup.id not in self._supply_contested
            or units < _FEWEST_PIECES * cfg.supply_piece_units
            or len(obs.contracts) >= cfg.supply_split_live_limit
            or self._contracts_signed >= cfg.supply_split_budget_share * cfg.contract_budget  # type: ignore[attr-defined]
        ):
            return [units]
        count = min(cfg.supply_max_pieces, units // cfg.supply_piece_units)
        size, extra = divmod(units, count)
        return [size + (i < extra) for i in range(count)]

    # ------------------------------------------------------------------ standing in line

    def _supply_stand_offer(
        self, obs: Observation, sup: SupplierInfo, claimed: dict[int, int], duration: int
    ) -> int | None:
        """What a request waiting at ``sup`` offers, or ``None`` if none should wait there: the
        supplier has room (an ordinary order gets it) or requests left there were given up too often."""
        cfg = self.cfg  # type: ignore[attr-defined]
        known = self._supply_known
        if sup.free - claimed.get(sup.id, 0) >= cfg.min_order_qty:
            return None
        if known.stood_in_vain.get(sup.id, 0) - known.stood.get(sup.id, 0) >= cfg.supply_standing_failures:
            return None
        # Never more than a renewal offers: a request in line must not take the slot of a contract
        # that is being renewed (two bots doing this to each other would only bid themselves up).
        renewal = self._supply_offer(obs, sup, cfg.min_order_qty, claimed, renewal=True, duration=duration)
        if renewal is None:
            return None
        return min(sup.price + cfg.supply_standing_premium, renewal)

    def _supply_stand_at(
        self, obs: Observation, claimed: dict[int, int], duration: int
    ) -> tuple[SupplierInfo, int] | None:
        """The supplier without room where a request of ours should wait for capacity, and its
        offer: the cheapest one, and among equals the one where fewest of ours already wait."""
        ours: dict[int, int] = {}
        for sup_id in self._supply_standing.values():
            ours[sup_id] = ours.get(sup_id, 0) + 1
        best: tuple[int, int, int] | None = None
        for sup in obs.suppliers.values():
            offer = self._supply_stand_offer(obs, sup, claimed, duration)
            if offer is None:
                continue
            key = (offer, ours.get(sup.id, 0), sup.id)
            if best is None or key < best:
                best = key
        return None if best is None else (obs.suppliers[best[2]], best[0])

    def _supply_stand(
        self,
        obs: Observation,
        store_id: int,
        stand: tuple[SupplierInfo, int],
        orders: Sequence[Action],
        duration: int,
        budget: int,
    ) -> SubmitContract | None:
        """One more request in the queue of a full supplier, for units this store pays
        ``supply_standing_gain`` or more above its offer and whose contracts end soon. It is paid
        like any contract and waits; when capacity is let go there, it is first in line among the
        requests at its offer, and what it replaces is simply not renewed."""
        cfg = self.cfg  # type: ignore[attr-defined]
        sup, offer = stand
        horizon = max(cfg.min_duration, cfg.supply_dear_duration)
        dear = total = waiting = 0
        for c in obs.contracts:
            if c.store_id != store_id:
                continue
            if not c.active:
                waiting += c.qty if c.id in self._supply_standing else 0
                continue
            total += c.qty
            if c.price >= offer + cfg.supply_standing_gain and c.end_tick - obs.tick <= horizon:
                dear += c.qty
        for order in orders:
            if isinstance(order, SubmitContract):
                total += order.qty
                if order.price >= offer + cfg.supply_standing_gain and order.duration <= horizon:
                    dear += order.qty
        units = min(dear, math.floor(total * cfg.supply_standing_share)) - waiting
        units = min(units, max(cfg.min_order_qty, math.floor(total * cfg.supply_standing_piece)))
        length = min(duration, cfg.supply_standing_duration)
        if length < cfg.supply_swap_min_duration or offer <= 0:
            return None
        locked = sum(c.price * c.qty * c.duration for c in obs.contracts if not c.active)
        allowance = min(float(budget), cfg.supply_wait_cash_share * obs.balance - locked)
        units = min(units, int(allowance // (offer * length)))
        if units < cfg.min_order_qty:
            return None
        self._supply_stand_new.add((sup.id, store_id, units, obs.tick + length))
        return SubmitContract(sup.id, store_id, units, offer, length)

    # ------------------------------------------------------------------ renewing, waiting, ending

    def _supply_renewed_in_place(self, obs: Observation, c: ContractInfo) -> bool:
        """Whether the successor of ``c`` has to be signed at the supplier of ``c``: no supplier that
        costs as little has room for its units, so an order placed two ticks early (the base's roll)
        would go to a dearer one. Decided once per contract, the first time the roll is considered."""
        plan = self._supply_plan.get(c.id)
        if plan is None:
            cfg = self.cfg  # type: ignore[attr-defined]
            sup = obs.suppliers.get(c.supplier_id)
            plan = sup is not None and not any(
                s.price <= sup.price and s.free >= c.qty for s in obs.suppliers.values()
            )
            if plan:
                # A short successor misses too large a share of its deliveries (one per cycle).
                length = self._supply_successor_length(obs, c, math.floor(obs.balance * cfg.max_cash_share))
                plan = length is not None and length >= cfg.supply_swap_min_duration
                if plan and cfg.supply_saving_offer and sup is not None and length is not None:
                    # ... and only when some offer there is expected to save over the alternative.
                    plan = self._supply_offer(obs, sup, c.qty, {}, renewal=True, duration=length) is not None
            self._supply_plan[c.id] = plan
        return plan

    def _supply_successor_length(self, obs: Observation, c: ContractInfo, budget: int) -> int | None:
        return self._duration(obs, c.qty, budget)  # type: ignore[attr-defined,no-any-return]

    def _retiring(self, obs: Observation, c: ContractInfo, ticks_before_end: int) -> bool:
        retiring = super()._retiring(obs, c, ticks_before_end)  # type: ignore[misc]
        if not retiring or not self._supply_on("supply_swap_roll"):
            return retiring
        # A contract renewed in place stays in the pipeline until the decision that swaps it.
        return not self._supply_renewed_in_place(obs, c)

    def _retire(self, obs: Observation, already_cancelled: set[int]) -> list[int]:
        out = list(super()._retire(obs, already_cancelled))  # type: ignore[misc]
        swap = self._supply_on("supply_swap_roll")
        wait = self._supply_on("supply_queue_wait")
        if not (swap or wait):
            return out
        cfg = self.cfg  # type: ignore[attr-defined]
        taken = set(out) | already_cancelled
        budget = math.floor(obs.balance * cfg.max_cash_share)
        waiters: dict[int, list[ContractInfo]] = {}  # supplier -> requests of ours waiting in its queue
        for c in obs.contracts:
            if not c.active and c.id not in taken:
                waiters.setdefault(c.supplier_id, []).append(c)
        for c in sorted(obs.contracts, key=lambda c: c.id):
            if c.id in taken or not super()._retiring(obs, c, _END_BEFORE_TICKS):  # type: ignore[misc]
                continue
            late = c.start_tick is not None and c.start_tick > c.end_tick - c.duration + _FIRST_QUEUE_STEP_AFTER_TICKS
            if swap and self._supply_renewed_in_place(obs, c):
                sup = obs.suppliers.get(c.supplier_id)
                duration = self._supply_successor_length(obs, c, budget)
                if sup is None or duration is None or duration < cfg.supply_swap_min_duration:
                    continue  # no cash for a successor of a useful length: it runs out
                offer = self._supply_offer(obs, sup, c.qty, {}, renewal=True, duration=duration)
                if offer is None:
                    offer = c.price  # planned as a renewal: keep what the old contract paid
                # A request of ours that already waits there at no lower an offer is older than any
                # successor: if it fits, the slot goes to it, and only what it leaves needs a contract.
                room = c.qty + sup.free
                fed = []
                for waiter in sorted(waiters.get(sup.id, ()), key=lambda w: (-w.price, w.id)):
                    if waiter.price >= offer and waiter.qty <= room:
                        room -= waiter.qty
                        fed.append(waiter)
                units = min(c.qty, room)
                if offer * units * duration > budget:
                    continue
                for waiter in fed:
                    waiters[sup.id].remove(waiter)
                    self._supply_fed.add(waiter.id)
                budget -= offer * units * duration
                self._supply_swaps.append(_Swap(c, offer, units))
                self._supply_known.renewed[sup.id] = self._supply_known.renewed.get(sup.id, 0) + 1
                out.append(c.id)
            elif wait and late:
                # It waited in the queue: the ticks it waited are refunded only if it is ended
                # before its end tick, and they are worth more than its last delivery.
                out.append(c.id)
        return out

    def _pipeline(self, obs: Observation, contracts: Sequence[ContractInfo]) -> int:
        total = super()._pipeline(obs, contracts)  # type: ignore[misc]
        if self._supply_bypass or not self._supply_standing:
            return total
        lead = FIRST_DELIVERY_AFTER_TICKS
        # A standing request is not supply until it has capacity: nothing is planned around it.
        return total - sum(
            c.qty for c in contracts
            if not c.active and c.id in self._supply_standing and c.id not in self._supply_fed
            and c.end_tick >= obs.tick + lead
        )

    # ------------------------------------------------------------------ how long

    def _supply_store_allowance(self, obs: Observation, qty: int, duration: int, left: int, spent: int) -> int:
        """What one store's new orders may spend of what is ``left`` this decision. When the round's
        budget cannot buy every store's shortfall at the chosen length, each store gets the share of
        it that its shortfall is of the total: every store then holds about the same share of its
        demand, so all clear at about the same price, where the next unit earns as much in each
        (on a linear demand curve the marginal revenue is ``R (1 - 2 q / pool)``). The base hands
        the whole budget to the stores in turn, which leaves the last ones empty while the first
        sells cheap."""
        round_ = self._supply_round
        if round_ is None or round_[0] != obs.tick or round_[1] <= 0 or not obs.suppliers:
            return left
        _, units, budget = round_
        cheapest = min(s.price for s in obs.suppliers.values())
        if units * cheapest * duration <= budget:
            return left  # capital does not bind: nothing to share out
        return max(0, min(left, math.floor(budget * qty / units) - spent))

    def _duration(self, obs: Observation, units_per_tick: int = 0, budget: int = 0) -> int | None:
        if units_per_tick > 0:
            # The last call in a decision before its orders is the base's, for all stores' shortfalls.
            self._supply_round = (obs.tick, units_per_tick, budget)
        duration = super()._duration(obs, units_per_tick, budget)  # type: ignore[misc]
        if duration is None or self._supply_bypass or units_per_tick <= 0 or not obs.suppliers:
            return duration
        cfg = self.cfg  # type: ignore[attr-defined]
        if cfg.supply_growth_duration:
            grown = self._supply_growth_length(obs, units_per_tick, budget)
            if grown is not None:
                duration = grown
        return duration

    def _supply_tied(self, obs: Observation, duration: int) -> float:
        """Ticks of its own price that one unit of steady flow keeps tied up in contracts of
        ``duration`` ticks renewed without a gap: the whole price until the first delivery, one tick
        less after each delivery, averaged over the ticks between two signings."""
        cfg = self.cfg  # type: ignore[attr-defined]
        rolled = bool(cfg.roll_contracts) and duration >= cfg.min_roll_duration
        key = (duration, rolled)
        tied = self._supply_tied_memo.get(key)
        if tied is None:
            deliveries = duration - 1 - (_END_BEFORE_TICKS if rolled else 0)
            if deliveries < 1:
                tied = math.inf
            else:
                outstanding = FIRST_DELIVERY_AFTER_TICKS * duration
                outstanding += sum(duration - i for i in range(1, deliveries + 1))
                tied = outstanding / deliveries
            self._supply_tied_memo[key] = tied
        return tied

    def _supply_growth_length(self, obs: Observation, units_per_tick: int, budget: int) -> int | None:
        """The contract length whose steady regime earns most per tick with the capital we have, or
        ``None`` when capital is not what limits us (or something needed is unknown): the base's
        length stands. Capital ``K`` carries ``q = K / (price x tied(D))`` units per tick; they
        sell at the price that clears ``q`` on our stores' demand curve and cost ``price x
        overhead(D)`` each."""
        cfg = self.cfg  # type: ignore[attr-defined]
        longest = BaselineAgent._duration(self, obs)  # type: ignore[arg-type]
        if longest is None or longest <= cfg.min_duration:
            return None
        price = min(s.price for s in obs.suppliers.values()) + cfg.queue_premium
        reservation = reservation_price(obs.params.demand_elasticity_k, obs.wholesale_mean)
        pool = 0
        for store_id in obs.my_store_ids:
            pools = zone_pools(obs, store_id)
            if pools is None:
                return None
            pool += sum(pools)
        if price <= 0 or pool <= 0 or reservation <= price:
            return None
        lead = FIRST_DELIVERY_AFTER_TICKS
        wanted = units_per_tick + sum(c.qty for c in obs.contracts if c.end_tick >= obs.tick + lead)
        capital = obs.balance + sum(c.price * c.qty * max(0, c.end_tick - obs.tick) for c in obs.contracts)
        if capital >= price * self._supply_tied(obs, longest) * wanted:
            return None  # the capital carries everything at the longest length
        if cfg.supply_growth_irr:
            return self._supply_irr_length(obs, units_per_tick, budget, price, reservation, pool,
                                           wanted - units_per_tick, longest)
        best: tuple[float, int] | None = None
        for length in range(cfg.min_duration, longest + 1):
            units = min(float(wanted), capital / (price * self._supply_tied(obs, length)))
            retail = reservation * (1.0 - units / pool)
            earned = units * (retail - price * self._overhead(obs, length))  # type: ignore[attr-defined]
            if best is None or (earned, length) > best:
                best = (earned, length)
        if best is None or best[0] <= 0:
            return None
        length = best[1]
        # Never a length at which the cash on hand buys less than the smallest order.
        while length > cfg.min_duration and budget // (price * length) < cfg.min_order_qty:
            length -= 1
        return length

    def _supply_irr_length(
        self, obs: Observation, units_per_tick: int, budget: int, price: int, reservation: float, pool: int,
        coming: int, longest: int,
    ) -> int | None:
        """``enhanced_v4``'s ``growth_start`` length (the team's rule, ported): the length whose one
        contract returns most per tick on the cash it ties up, each unit earning its marginal revenue
        on our stores' demand line ``p(q) = R (1 - q / pool)`` given the ``coming`` units already
        bought; then at least the longest length the budget pays for whole."""
        cfg = self.cfg  # type: ignore[attr-defined]
        kept = 1.0 - self._supply_penalty(obs)

        def sells_at(units: float) -> float:
            return reservation * max(0.0, 1.0 - units / pool)

        def rate(length: int) -> float:
            units = min(units_per_tick, budget // (price * length))
            if units < cfg.min_order_qty:
                return -1.0
            revenue = (sells_at(coming + units) * (coming + units) - sells_at(coming) * coming) / units
            rolled = bool(cfg.roll_contracts) and length >= cfg.min_roll_duration
            last = length - (_END_BEFORE_TICKS if rolled else 0)
            refund = (_END_BEFORE_TICKS + 1) * kept * price if rolled else 0.0
            if last < FIRST_DELIVERY_AFTER_TICKS:
                return -1.0
            paid = float(price * length)

            def back(v: float) -> float:
                return revenue * sum(v**k for k in range(FIRST_DELIVERY_AFTER_TICKS, last + 1)) + refund * v**last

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

        best = max(range(cfg.min_duration, longest + 1), key=lambda length: (rate(length), length))
        if rate(best) <= 0:
            return None
        whole = budget // max(1, units_per_tick * price)  # the longest contract that pays for every unit
        return max(best, min(whole, longest))
