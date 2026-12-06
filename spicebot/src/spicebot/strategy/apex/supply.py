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
  ``(1 - kept) k c``. ``supply_queue_wait`` lets it wait and buys its units elsewhere meanwhile.
* An ACTIVE contract is never displaced, and capacity that is cancelled goes to the queue before
  anybody sees it free. A contract at a full supplier is therefore renewed at that supplier by
  cancelling it and signing its successor in the same decision (``supply_swap_roll``): only
  requests already queued there can take the slot, the price per delivered unit is the roll's, and
  the slice misses one delivery per cycle. The base's roll orders the successor two ticks early,
  which at a full supplier sends it to a dearer one and shows the cheap capacity to everybody.
* A premium buys priority in one supplier's queue and nothing else. It is paid only where that
  queue has shown that list price loses (``supply_learned_premium``), starting from a prior (the
  suppliers the market cannot do without), and never above what the capacity is worth: the list
  price of the next dearer supplier that has room.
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
#: The switches of this module; with all of them off it does not touch a decision.
_SWITCHES = (
    "supply_learned_premium",
    "supply_swap_roll",
    "supply_queue_wait",
    "supply_growth_duration",
    "supply_standing_orders",
)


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
            if c.active or c.end_tick - obs.tick < cfg.supply_wait_min_left:
                continue
            if c.id not in self._supply_standing and (
                not cfg.supply_queue_wait or obs.tick - (c.end_tick - c.duration) > cfg.supply_wait_ticks
            ):
                continue  # waited long enough: the base's patience runs from here
            locked = c.price * c.qty * c.duration
            if locked > allowance:
                continue
            allowance -= locked
            self._supply_waiting.add(c.id)
            # The base cancels a queued contract once this clock has run for queue_patience_ticks.
            self._queued_since[c.id] = obs.tick  # type: ignore[attr-defined]

    # ------------------------------------------------------------------ which supplier, what offer

    def _supply_ladder_of(self, obs: Observation) -> list[SupplierInfo]:
        return sorted(obs.suppliers.values(), key=lambda s: (s.price, s.id))

    def _supply_set_priors(self, obs: Observation, market: int) -> None:
        """The premium before a supplier's queue has taught us anything: ``supply_premium_start``
        at the suppliers the market cannot do without (everything up to and including them, cheapest
        first, is less than the market buys), nothing at the others, which will have room."""
        cfg = self.cfg  # type: ignore[attr-defined]
        known = self._supply_known
        through = 0
        for sup in self._supply_ladder_of(obs):
            through += sup.capacity
            needed = through <= market * cfg.supply_prior_factor
            known.premium.setdefault(sup.id, cfg.supply_premium_start if needed else 0)

    def _supply_offer(
        self, obs: Observation, sup: SupplierInfo, units: int, claimed: dict[int, int], *, renewal: bool
    ) -> int:
        """List price plus the premium this supplier's queue has asked for so far, kept under what
        the capacity is worth: ``supply_value_margin`` below the list price of the cheapest dearer
        supplier that has room for the same units now."""
        cfg = self.cfg  # type: ignore[attr-defined]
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
        if not cfg.supply_learned_premium:
            more, cost = super()._order(  # type: ignore[misc]
                obs, store_id, left, duration, budget - spent, claimed, held, share, market
            )
            return [*orders, *more], spent + cost
        # The rest goes to the suppliers with room, cheapest offer first.
        self._supply_set_priors(obs, market)
        offers = {s.id: self._supply_offer(obs, s, cfg.min_order_qty, claimed, renewal=False)
                  for s in obs.suppliers.values()}
        stand = self._supply_stand_at(obs, claimed) if cfg.supply_standing_orders else None
        for sup in sorted(obs.suppliers.values(), key=lambda s: (offers[s.id], s.price, s.id)):
            if left < cfg.min_order_qty:
                break
            room = sup.free - claimed.get(sup.id, 0)
            fair = math.floor(sup.capacity * share * cfg.fair_share_factor) - held.get(sup.id, 0)
            chunk = min(left, room, fair)
            if chunk >= cfg.min_order_qty:
                offer = self._supply_offer(obs, sup, chunk, claimed, renewal=False)
                length = duration
                if stand is not None and offer >= stand[1] + cfg.supply_standing_gain:
                    # Capacity that a request waiting in line may soon replace is bought for a short time.
                    length = min(duration, max(cfg.min_duration, cfg.supply_dear_duration))
                if offer > 0:
                    chunk = min(chunk, (budget - spent) // (offer * length))
                if chunk >= cfg.min_order_qty:
                    order = SubmitContract(sup.id, store_id, chunk, offer, length)
                    orders.append(order)
                    spent += order.cost
                    claimed[sup.id] = claimed.get(sup.id, 0) + chunk
                    held[sup.id] = held.get(sup.id, 0) + chunk
                    left -= chunk
            if cfg.supply_standing_orders and left >= cfg.min_order_qty:
                # What is still needed goes to a dearer supplier: this one, now without room, is
                # where a request can wait (if nothing cheaper is).
                found = self._supply_stand_offer(obs, sup, claimed)
                if found is not None and (stand is None or found < stand[1]):
                    stand = (sup, found)
        if stand is not None:
            request = self._supply_stand(obs, store_id, stand, orders, duration, budget - spent)
            if request is not None:
                orders.append(request)
                spent += request.cost
        return orders, spent

    # ------------------------------------------------------------------ standing in line

    def _supply_stand_offer(self, obs: Observation, sup: SupplierInfo, claimed: dict[int, int]) -> int | None:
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
        return min(
            sup.price + cfg.supply_standing_premium,
            self._supply_offer(obs, sup, cfg.min_order_qty, claimed, renewal=True),
        )

    def _supply_stand_at(self, obs: Observation, claimed: dict[int, int]) -> tuple[SupplierInfo, int] | None:
        """The supplier without room where a request of ours should wait for capacity, and its
        offer: the cheapest one, and among equals the one where fewest of ours already wait."""
        ours: dict[int, int] = {}
        for sup_id in self._supply_standing.values():
            ours[sup_id] = ours.get(sup_id, 0) + 1
        best: tuple[int, int, int] | None = None
        for sup in obs.suppliers.values():
            offer = self._supply_stand_offer(obs, sup, claimed)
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
                offer = self._supply_offer(obs, sup, c.qty, {}, renewal=True)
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

    def _duration(self, obs: Observation, units_per_tick: int = 0, budget: int = 0) -> int | None:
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
