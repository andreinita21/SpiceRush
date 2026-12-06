"""Real field: clones of the teams met on the teams' practice server (games 7 and 12 on the
Sunday40 map, 13, 17 and 20 on maps of their own, 5-6 December 2026; exports in
``battles/exports/``, forensics and validation in ``docs/apex/realfield.md``).

Every other opponent in this package was written by us. These were written from what real teams
did: the auction rules come from the accepted-bid logs (who bid, when in the round and how much),
the shop rules from the full match exports (price paths, supplier shares, contract lengths, when a
team stopped playing). Where the data does not settle a rule the plainest one consistent with it
is used and listed as an assumption in the report. They are tuned to the data, not to win or lose
against SpiceBot, and import no strategy of ours. ``REAL_TEAMS`` says which clone plays which real
team in each match; the line-ups ``real20`` (game 12), ``real13``, ``real17``, ``real20b`` (game 7)
and ``realg20`` are built from it in ``arena/duel.py``.

Kinds of game 12 (the later kinds are described in their classes below):

* ``real_andrei70`` / ``real_andrei30`` / ``real_andrei20``: the open ladder. Opens a round with a
  small bid (cap / 18, or / 15), answers every visible bid by x1.5, later by x1.23-1.41, never
  above its cap; in the last 750 ms it answers by one opening bid. Cheap suppliers at list price,
  long contracts rolled in place, a price that starts at half the reservation price and rises
  one credit per fifth of the game.
* ``real_andrei5``: the silent fixed sniper (62.5% of cash, 340 ms before the end).
* ``real_diana1`` / ``real_diana2`` / ``real_diana3``: late sealed bids, 79% of cash once they are
  short of time; the lowest price of the field until their rating is near the top, one credit over
  list at the cheapest suppliers.
* ``real_stefan1`` / ``real_stefan2``: one sealed bid in the last 110 ms, proportional to the zones'
  population; 78% of what is left for the second store.
* ``real_ioan1`` / ``real_ioan2``: one bid of 59% of cash 250-420 ms before the end; the second
  sibling waits for the last rounds.
* ``real_octabot3`` / ``real_octabot4``: 5% over the visible price 750 ms before the end, 15-23%
  over it in the last 200 ms, capped at 46-48% of cash; a shop at the dearer suppliers, no rolling.
* ``real_rival_leader``: an anchor bid of 30% of its cap as the round opens, the cap itself if
  anyone bids in the last second.
* ``real_q_jumper`` / ``real_echipa13`` / ``real_sniper`` / ``real_echipa14``: a 50-credit opening
  bid on stores nobody opened, a raise over late bids; in game 12 all five teams of this author
  stopped acting at tick 235 (``stop_at``), their shelves emptied and their ratings fell to 0.5.

Timing. The real rounds last 10 s with a 500 ms bid cooldown; the simulator cuts a round in
250 ms slices. The clones keep a clock through ``auction_slice`` (sim/auction.py): the last three
slices are the last 750 ms of the real round at true scale, the first slices are its first
seconds. With 10 s rounds (40 slices) the mapping is exact to the slice; with the arena's 2 s
rounds (8 slices) the dead middle of the round is cut out and the ladder raises faster so that it
still reaches its cap. Without the clock hook every timed bid falls back to the final call.
"""

from __future__ import annotations

import math
import random
from collections.abc import Sequence
from typing import Any

from spicebot.core.model import (
    Action,
    CancelContract,
    ContractInfo,
    Observation,
    RoundInfo,
    SubmitContract,
    SupplierInfo,
)
from spicebot.sim.opponents.base import BaseOpponent
from spicebot.sim.opponents.challengers import LIVE_CONTRACT_LIMIT, _Challenger

#: Reservation price on the practice map: three times the mean list price of its seven suppliers
#: (21, 18, 18, 24, 21, 21, 21). Shop prices below are in that map's credits and are scaled by the
#: reservation price of the map being played.
SUNDAY_RESERVATION = 3 * 144 / 7
#: Starting cash of the practice games; amounts given in credits are scaled by the actual one.
SUNDAY_CASH = 100_000
#: A store counts as "good" (on Sunday40: one that serves two zones) from this share of the best
#: store's customers at equal ratings, and as "fair" (the larger one-zone stores) from this one.
GOOD_STORE = 0.75
FAIR_STORE = 0.47
#: The best stores only (254 customers and more on Sunday40).
TOP_STORE = 0.88
#: Smallest contract an order is cut into (the Andrei bots' pieces were 12-26 units in game 12).
PIECE_MIN = 12
#: Highest share of its selling price a delivered unit may cost through the contract length
#: (Erikobot-1 in game 20 signed 10-tick contracts with 7,170 in cash; 3-tick ones cost 1.5 x list).
COST_GUARD = 0.8
#: Live contracts kept free under the server's limit (cancels and renewals of one tick).
CONTRACT_MARGIN = 8
#: Slices before the end of a round from which the Andrei ladder only adds its opening bid.
LADDER_LATE = 5
#: Slices from the end of a round. FINAL is the last 250 ms (nobody can answer), LATE the slice
#: before (250-500 ms before the end), EARLY_LATE the one before that (500-750 ms).
FINAL, LATE, EARLY_LATE = 0, 1, 2


class _RealTeam(_Challenger):
    """Shared plumbing of the clones: the round clock, one random plan per round, store measures
    relative to the map, and a shop driven by a price path (``_level``)."""

    snipe = False
    # --- shop
    roll = True                  # cancel a contract one tick before its end and renew it in place
    premium = 0                  # credits offered over the list price
    premium_from = 0.0           # ... at suppliers used above this share (0 = everywhere)
    premium_above_cheapest = False  # ... only at suppliers dearer than the cheapest
    max_duration: int | None = None  # longest contract it signs (None = the server's limit)
    start_duration = 5           # shortest contract it signs while cash is short
    buffer = 1.05                # deliveries ordered per unit of expected sales
    blind_orders = False         # order without looking at the shelf (the overflow is thrown away)
    max_cash_share = 0.9         # share of cash one tick's new contracts may commit
    patience = 2                 # ticks an order may wait in a supplier queue before it is given up
    max_over_cheapest: int | None = None  # buys only where the list price is at most the cheapest + this
    pieces = 1                   # contracts an order is cut into (small ones fit leftover capacity)
    most_room = False            # buys first where the most capacity is free, not where it is cheapest
    escalate = 0                 # after an order given up unserved, offer up to this much over list there
    stop_at: float | None = None  # share of the game after which the team does nothing at all

    def __init__(self, rng: random.Random) -> None:
        super().__init__(rng)
        self._slice: int | None = None
        self._plans: dict[int, dict[str, Any]] = {}
        self._best: float | None = None
        self._maxed_since: dict[int, int] = {}
        self._slots = 0  # contracts this tick may still add under the live-contract limit
        self._failed: dict[int, int] = {}  # supplier -> orders given up there unserved, since the last served

    # ================================================================== clock and round plan

    def auction_slice(self, index: int, slices: int) -> bool:
        """The simulator's clock (sim/auction.py): slice ``index`` of ``slices`` begins. Returns
        whether the team wants to be asked for a bid now even if the visible price did not move."""
        self._slice = index
        return self._wake(index, slices - 1 - index)

    def _wake(self, index: int, late: int) -> bool:
        return False

    @staticmethod
    def _slices(obs: Observation) -> int:
        rules = obs.auction
        if rules is None or rules.poll_interval_ms <= 0:
            return 1
        return max(1, round(rules.round_duration_s * 1000 / rules.poll_interval_ms))

    def _window(self, obs: Observation, slices_before_end: int) -> int:
        """A window before the deadline given in real slices, shortened in short rounds so that it
        never reaches back into the opening of the round."""
        return min(slices_before_end, max(2, self._slices(obs) // 4))

    def _at(self, late: int, when: int) -> bool:
        """Is this the slice ``when`` slices before the last one? Without a clock: the final call."""
        return late == when if self._slice is not None else late == FINAL

    def _plan(self, obs: Observation, rnd: RoundInfo) -> dict[str, Any]:
        plan = self._plans.get(rnd.round_id)
        if plan is None:
            open_ids = {r.round_id for r in obs.open_rounds}
            self._plans = {k: v for k, v in self._plans.items() if k in open_ids}
            plan = {"calls": 0, "bids": 0, "seen": (0, None)}
            plan.update(self._draw(obs, rnd))
            self._plans[rnd.round_id] = plan
        return plan

    def _draw(self, obs: Observation, rnd: RoundInfo) -> dict[str, Any]:
        """The random choices of one round, drawn once so that they do not change within it."""
        return {}

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        if obs.auction is None or self.slots_left(obs) <= 0:
            return None
        plan = self._plan(obs, rnd)
        slices = self._slices(obs)
        if self._slice is not None:
            index, late = self._slice, slices - 1 - self._slice
        else:  # no clock: the first call is the opening, the final call is the deadline
            index, late = (0 if plan["calls"] == 0 else 1), (FINAL if final else slices)
        if final:
            late = FINAL
        state = (rnd.high_bid, rnd.leader)
        news = state != plan["seen"]  # the visible price moved since this team last looked
        plan["calls"] += 1
        plan["seen"] = state
        if rnd.leader == obs.me:
            return None
        amount = self._bid(obs, rnd, plan, index, late, news)
        bid = None if amount is None else self.legal_bid(obs, rnd, amount)
        if bid is not None:
            plan["bids"] += 1
        return bid

    def _bid(self, obs: Observation, rnd: RoundInfo, plan: dict[str, Any], index: int, late: int,
             news: bool) -> float | None:
        raise NotImplementedError

    # ================================================================== store measures

    @staticmethod
    def _cash_scale(obs: Observation) -> float:
        return (obs.auction.starting_balance if obs.auction else SUNDAY_CASH) / SUNDAY_CASH

    @staticmethod
    def _nominal(obs: Observation, zone_names: Sequence[str]) -> float:
        """Customers at equal ratings once every store is sold: zone population over its stores."""
        by_name = {z.name: z for z in obs.zones.values()}
        total = 0.0
        for name in zone_names:
            zone = by_name.get(name)
            if zone is not None:
                total += zone.population / max(1, len(zone.store_ids))
        return total

    def _quality(self, obs: Observation, rnd: RoundInfo) -> float:
        """The store's customers at equal ratings as a share of the best store's on this map."""
        mine = self._nominal(obs, rnd.zone_names)
        if self._best is None:
            names = {z.id: z.name for z in obs.zones.values()}
            best = 0.0
            for store in obs.stores.values():
                if store.zone_ids:
                    best = max(best, self._nominal(obs, [names[z] for z in store.zone_ids if z in names]))
            if best <= 0 or not all(z.complete for z in obs.zones.values()):
                return 1.0 if best <= 0 else min(1.0, mine / max(best, mine))
            self._best = best
        return min(1.0, mine / self._best) if self._best > 0 else 1.0

    @staticmethod
    def _progress(obs: Observation) -> float:
        """Share of the auction's rounds already closed."""
        return obs.rounds_closed / max(1, len(obs.stores))

    def _shares_zone(self, obs: Observation, rnd: RoundInfo) -> bool:
        """Does the store on offer serve a zone one of this team's stores already serves?"""
        names = {z.id: z.name for z in obs.zones.values()}
        mine = {names.get(z) for sid in obs.my_store_ids for z in (obs.stores[sid].zone_ids or ())}
        return any(name in mine for name in rnd.zone_names)

    # ================================================================== shop

    def _elapsed(self, obs: Observation) -> float:
        """Share of the game already played (the length is known at least as a lower bound)."""
        return obs.tick / max(1, obs.playing_ticks or 10 * (obs.max_contract_duration or 50))

    def _level(self, obs: Observation, store_id: int) -> float:
        """The price this kind wants to sell at, in Sunday40 credits."""
        raise NotImplementedError

    def _credits(self, obs: Observation, sunday: float) -> int:
        return max(1, round(sunday * self.reservation(obs) / SUNDAY_RESERVATION))

    def _at_top(self, obs: Observation, store_id: int, start: float, top: float, every: int) -> float:
        """Once the store's rating is at the maximum: one credit more every ``every`` ticks."""
        store = obs.stores.get(store_id)
        if store is None or store.rating < obs.params.max_rating - 0.01:
            self._maxed_since.pop(store_id, None)
            return start
        since = self._maxed_since.setdefault(store_id, obs.tick)
        return min(top, start + (obs.tick - since) // max(1, every))

    def _offer_at(self, obs: Observation, supplier_id: int) -> int:
        sup = obs.suppliers[supplier_id]
        used = sup.used / sup.capacity if sup.capacity else 1.0
        extra = min(self.escalate, self._failed.get(supplier_id, 0))
        if self.premium_above_cheapest and sup.price <= self.cheapest_price(obs):
            return sup.price + extra
        return sup.price + max(extra, self.premium if self.premium > 0 and used >= self.premium_from else 0)

    def _note_queues(self, obs: Observation, gone: set[int]) -> None:
        """Count the orders given up unserved per supplier (the next offer there goes up by one, up
        to ``escalate``) and forget them once an order there is served."""
        for c in obs.contracts:
            if c.id in gone and not c.active:
                self._failed[c.supplier_id] = self._failed.get(c.supplier_id, 0) + 1
            elif c.active and c.start_tick == obs.tick:
                self._failed.pop(c.supplier_id, None)

    def _usable(self, obs: Observation) -> list[SupplierInfo]:
        """The suppliers this kind buys from, cheapest first (some kinds never go past the cheapest
        price levels, whatever is free there)."""
        ranked = self.by_price(obs)
        if self.max_over_cheapest is None or not ranked:
            return ranked
        floor = ranked[0].price
        return [s for s in ranked if s.price <= floor + self.max_over_cheapest]

    def _duration(self, obs: Observation, qty: int, budget: int, price: int | None = None) -> int | None:
        """The longest contract the whole need can be paid for, never shorter than
        ``start_duration``: short of cash a team signs short contracts for all it needs (and buys
        fewer units only when even the shortest one is too dear). Never so short that a delivered
        unit (D paid ticks for D - 1 deliveries) costs more than ``COST_GUARD`` of the price it sells
        at: short contracts are what the cash-poor teams sign while they sell at the shelf-emptying
        price (41-64), not once the price is back at 27-33."""
        longest = self.legal_duration(obs, self.max_duration)
        if longest is None:
            return None
        if obs.playing_ticks:  # known at least as a lower bound: nothing is signed past it
            if obs.tick + 2 > obs.playing_ticks:
                return None
            longest = min(longest, max(2, obs.playing_ticks + 1 - obs.tick))
        shortest = min(longest, self.start_duration)
        usable = self._usable(obs)
        dear = max(1, self._offer_at(obs, usable[0].id) if usable else self.cheapest_price(obs) + self.premium)
        if price is not None:
            while shortest < longest and dear * shortest > COST_GUARD * price * (shortest - 1):
                shortest += 1
        for d in range(longest, shortest - 1, -1):
            if qty * dear * d <= budget:
                return d
        return shortest

    def _pieces(self, qty: int) -> list[int]:
        """An order cut into at most ``pieces`` near-equal contracts of at least ``PIECE_MIN`` units
        (small ones fit leftover capacity), never more than the live-contract limit leaves."""
        n = max(1, min(self.pieces, qty // PIECE_MIN, self._slots))
        self._slots -= n
        return [qty // n + (1 if i < qty % n else 0) for i in range(n)]

    def _supply(self, obs: Observation, store_id: int, need: int, duration: int, budget: int,
                claimed: dict[int, int], rolled: Sequence[ContractInfo], waiting: set[int]) -> list[SubmitContract]:
        """Contracts for ``need`` units per tick: first back where a contract was just cancelled
        for renewal (the capacity it frees is taken again at once, at the same length as the rest of
        the order), then wherever there is room, cheapest first. ``claimed`` holds the room already
        taken this tick and the team's own orders still queued; a supplier in ``waiting`` (an order
        of an earlier tick still queued there, or one just given up) gets no new order: the team
        bridges at the next supplier instead of stacking orders in a queue."""
        out: list[SubmitContract] = []
        left, spent = need, 0

        def place(sup_id: int, qty: int) -> int:
            nonlocal spent
            offer = self._offer_at(obs, sup_id)
            chunk = min(qty, (budget - spent) // max(1, offer * duration))
            if chunk < 1 or self._slots < 1:
                return 0
            for piece in self._pieces(chunk):
                out.append(SubmitContract(sup_id, store_id, piece, offer, duration))
            spent += chunk * offer * duration
            return chunk

        for c in rolled:
            if left <= 0 or c.supplier_id not in obs.suppliers:
                break
            left -= place(c.supplier_id, min(left, c.qty))
        usable = self._usable(obs)
        if self.most_room:  # the supplier with the most free room first, whatever its price
            usable.sort(key=lambda x: (-(x.free - claimed.get(x.id, 0)), x.price, x.id))
        for sup in usable:
            if left <= 0:
                break
            if sup.id in waiting:
                continue
            room = min(sup.free - claimed.get(sup.id, 0), sup.capacity)
            if room < 1:
                continue
            took = place(sup.id, min(left, room))
            claimed[sup.id] = claimed.get(sup.id, 0) + took
            left -= took
        return out

    def _queue_state(self, obs: Observation, gone: set[int]) -> tuple[dict[int, int], set[int]]:
        """The team's own units still queued per supplier, and the suppliers where an order of an
        earlier tick waits or one was just given up (see ``_supply``)."""
        claimed: dict[int, int] = {}
        waiting: set[int] = set()
        for c in obs.contracts:
            if c.active:
                continue
            if c.id in gone:
                waiting.add(c.supplier_id)
                continue
            claimed[c.supplier_id] = claimed.get(c.supplier_id, 0) + c.qty
            if c.end_tick - c.duration < obs.tick:
                waiting.add(c.supplier_id)
        return claimed, waiting

    def playing_actions(self, obs: Observation) -> Sequence[Action]:
        if self.stop_at is not None and self._elapsed(obs) >= self.stop_at:
            return []
        acts: list[Action] = list(self.stale_queued(obs, self.patience, self._queued_since))
        gone = {a.contract_id for a in acts if isinstance(a, CancelContract)}
        if self.escalate:
            self._note_queues(obs, gone)
        claimed, waiting = self._queue_state(obs, gone)
        may_order = self._allow_new_orders(obs)
        self._slots = LIVE_CONTRACT_LIMIT - CONTRACT_MARGIN - len(obs.contracts)
        wants: list[tuple[int, int, list[ContractInfo]]] = []
        prices: dict[int, int] = {}
        for sid in obs.my_store_ids:
            own = obs.own.get(sid)
            if own is None:
                continue
            level = self._credits(obs, self._level(obs, sid))
            rolled: list[ContractInfo] = []
            if self.roll and may_order:
                rolled = [c for c in obs.contracts if c.store_id == sid and c.active and c.id not in gone
                          and c.end_tick == obs.tick + 1 and self._rolling_pays(c.duration)]
                acts += [CancelContract(c.id) for c in rolled]
                gone |= {c.id for c in rolled}
            stock_next = min(own.capacity, own.stock + self._arriving(obs, sid, gone))
            # Short of goods a team does not sell them at its usual price: it asks the price at
            # which the shelf just empties (the high opening prices of the cash-poor teams).
            price = self.closed(obs) if stock_next <= 0 else max(level, self._sell_out_price(obs, sid, stock_next))
            acts += self.set_price(obs, sid, price)
            prices[sid] = level if stock_next <= 0 else price
            if not may_order:
                continue
            target = min(own.capacity, math.ceil(self.willing(obs, sid, level) * self.buffer))
            have = self.pipeline(obs, sid, ahead=2, exclude=gone)
            need = target - have
            if not self.blind_orders:
                left_after = max(0, stock_next - min(stock_next, self.willing(obs, sid, price)))
                need -= max(0, left_after - target)
                need = min(need, own.capacity - left_after - have)
            if need < max(1, math.ceil(0.05 * target)):
                continue
            wants.append((sid, need, rolled))
        # One tick's cash is shared between the stores in proportion to what each lacks (a team
        # with two stores supplies both from the first tick).
        cash = int(self.spare_cash(obs) * self.max_cash_share)
        total = sum(need for _, need, _ in wants)
        for sid, need, rolled in wants:
            budget = cash * need // max(1, total)
            duration = self._duration(obs, need, budget, prices[sid])
            if duration is None:
                continue
            orders = self._supply(obs, sid, need, duration, budget, claimed, rolled, waiting)
            self._submitted += len(orders)
            acts += orders
        return acts


# ====================================================================== Andrei: the open ladder


class _Ladder(_RealTeam):
    """Opens with cap / ``steps`` as the round begins and climbs against every visible bid."""

    steps = 18                   # the cap is this many opening bids
    appetite = 1.0               # sibling multiplier on the first-store cap
    noise = 0.22                 # spread (log) of the cap around the fitted value
    join = 0.75                  # chance to enter a round for a first store it would bid on
    open_first = 0.7             # ... and then to open it rather than wait for a rival's bid
    second_join = 0.5            # chance to enter a round for a second store
    second_base = 0.42           # second-store cap as a share of cash when 40% of the rounds are closed
    second_max = 0.81            # ... and at most
    second_quality = 0.0         # second store only from this quality on
    late_level: tuple[tuple[float, float], ...] = ()  # (share of the game, price) steps at the end
    pieces = 6                   # each order in about six equal contracts (game 12 contracts table)
    patience = 4                 # Andrei 70% / 30% gave up a never-activated order after 2-4 ticks
    escalate = 2                 # 5-27% of its contracts at +1 / +2, signed after a failed order

    def _wake(self, index: int, late: int) -> bool:
        return index <= 2  # it opens as soon as its cooldown from the previous round allows

    def _draw(self, obs: Observation, rnd: RoundInfo) -> dict[str, Any]:
        quality = self._quality(obs, rnd)
        progress = self._progress(obs)
        cap = None
        if self.owned(obs) == 0:
            if self.rng.random() < self.join:
                cap = self._first_cap(obs, quality, progress)
        elif quality >= self.second_quality and self.rng.random() < self.second_join:
            share = self.second_base + 2.2 * (progress - 0.4)
            cap = obs.balance * max(0.15, min(self.second_max, share))
        return {"cap": cap, "open": self.rng.random() < self.open_first, "answers": 0}

    def _first_cap(self, obs: Observation, quality: float, progress: float) -> float | None:
        """Game 12 fit: cash x 0.4457 x q^1.93 / (share of rounds left)^0.885 (23 caps, sd 0.27 in logs)."""
        if not (quality >= GOOD_STORE or (progress >= 0.4 and quality >= FAIR_STORE)):
            return None
        left = max(1, self._rounds_left(obs)) / max(1, len(obs.stores))
        share = 0.4457 * quality ** 1.93 / left ** 0.885 * self.appetite
        return obs.balance * min(0.85, share * math.exp(self.rng.gauss(0.0, self.noise)))

    def _catch_up(self, obs: Observation) -> float:
        """The raise that still reaches the cap in a round too short for the real ladder."""
        rules = obs.auction
        cooldown = max(1, math.ceil(rules.bid_cooldown_ms / max(1, rules.poll_interval_ms))) if rules else 2
        turns = max(1, (self._slices(obs) - 4) // cooldown)
        return float(self.steps) ** (1.0 / turns)

    def _bid(self, obs: Observation, rnd: RoundInfo, plan: dict[str, Any], index: int, late: int,
             news: bool) -> float | None:
        cap = plan["cap"]
        if cap is None or rnd.high_bid >= cap:
            return None
        opening = math.ceil(cap / self.steps)
        if rnd.high_bid == 0:
            return opening if plan["open"] and plan["bids"] == 0 and index <= 2 else None
        if late <= self._window(obs, LADDER_LATE):
            # In the last 1.5 s it answers a bid by one opening bid, and only where it had bid
            # (game 13, round 20: 76,000 at 8.53 s answered by 81,024 = +5,024 at 8.77 s).
            return min(cap, rnd.high_bid + opening) if plan["bids"] > 0 else None
        plan["answers"] += 1
        factor = 1.5 if plan["answers"] <= 2 else self.rng.uniform(1.23, 1.41)
        factor = max(factor, self._catch_up(obs))
        return min(cap, max(math.ceil(rnd.high_bid * factor), rnd.high_bid + opening))

    def _level(self, obs: Observation, store_id: int) -> float:
        elapsed = self._elapsed(obs)
        level = 30.0 if obs.tick < 8 else 31.0 + min(4, max(0, math.floor((elapsed + 0.15) * 5) - 1))
        for start, price in self.late_level:
            if elapsed >= start:
                level = price
        return level


class Andrei70(_Ladder):
    name = "real_andrei70"
    description = "Real field, Andrei 70%: open ladder to 18 opening bids, list-price supply rolled in place, price 31 rising to 40"
    appetite = 0.93
    second_base = 0.95
    second_max = 0.95
    second_quality = 0.9
    second_join = 1.0
    late_level = ((0.75, 36.0), (0.85, 39.0), (0.95, 40.0))


class Andrei30(_Ladder):
    name = "real_andrei30"
    description = "Real field, Andrei 30%: open ladder to 15 opening bids, bids for a second store with what is left, price 31 to 35"
    steps = 15
    appetite = 0.90


class Andrei20(_Ladder):
    name = "real_andrei20"
    description = "Real field, Andrei 20%: open ladder with the highest caps of the three, price 31 to 35"
    appetite = 1.2
    second_base = 0.66


class Andrei5(_RealTeam):
    """One fixed bid 340 ms before the end; never an answer."""

    name = "real_andrei5"
    description = "Real field, Andrei 5%: silent fixed bid of 62.5% of cash on a top store, 78% of the rest on a second one"
    pieces = 6                   # the Andrei shop (see _Ladder)
    patience = 4
    escalate = 2
    first_share = 0.625
    second_share = 0.78

    def _wake(self, index: int, late: int) -> bool:
        return late == LATE

    def _bid(self, obs: Observation, rnd: RoundInfo, plan: dict[str, Any], index: int, late: int,
             news: bool) -> float | None:
        if not self._at(late, LATE):
            return None
        quality = self._quality(obs, rnd)
        if self.owned(obs) == 0:
            return obs.balance * self.first_share if quality >= TOP_STORE else None
        if quality < 0.5 or self._shares_zone(obs, rnd):
            return None
        return obs.balance * self.second_share

    def _level(self, obs: Observation, store_id: int) -> float:
        return 30.0 if obs.tick < 8 else 31.0 + min(4, max(0, math.floor((self._elapsed(obs) + 0.15) * 5) - 1))


# ====================================================================== Diana, Stefan, Ioan: late sealed bids


class _RatingShop(_RealTeam):
    """A shop that prices low until its rating is high: ``base`` up to ``lift_from``, then rising
    to ``peak`` at the maximum rating, then a credit more every ``climb`` ticks up to ``top``."""

    base = 27.0
    lift_from = 3.9
    peak = 34.0
    top = 40.0
    climb = 8

    def _level(self, obs: Observation, store_id: int) -> float:
        store = obs.stores.get(store_id)
        rating = store.rating if store is not None else obs.params.initial_rating
        span = max(0.1, obs.params.max_rating - self.lift_from)
        if rating < self.lift_from:
            return self.base
        level = min(self.peak, self.base + math.ceil((rating - self.lift_from) / span * (self.peak - self.base)))
        return self._at_top(obs, store_id, level, self.top, self.climb)


class _Diana(_RatingShop):
    """Sealed late bids. Without a store past the middle of the auction it bids to win."""

    ramp_from = 0.32             # share of the game until which it sells at ``base``
    ramp_every = 0.046           # ... then one credit more per this share of the game (23 of 500 ticks)

    premium = 1
    max_over_cheapest = 1        # 99-100% of its units from list prices at most the cheapest + 1
    top = 41.0
    early = 0.0                  # chance to bid for a first store before the must-win phase
    must_win_from = 0.525        # share of the rounds closed after which a first store must be won

    def _open_slot(self, obs: Observation) -> int:
        return self._window(obs, 6)

    def _wake(self, index: int, late: int) -> bool:
        return late <= 6

    def _draw(self, obs: Observation, rnd: RoundInfo) -> dict[str, Any]:
        r = self.rng
        return {"early": r.random() < self.early, "share": r.uniform(0.65, 0.85), "opens": r.random() < 0.5,
                "slot": r.choice((EARLY_LATE,) * 3 + (LATE,) * 5 + (FINAL,) * 3), "keen": r.random() < 0.85,
                "low": r.random() < 0.25, "second": r.uniform(0.33, 0.355), "lowball": r.uniform(0.07, 0.16)}

    def _bid(self, obs: Observation, rnd: RoundInfo, plan: dict[str, Any], index: int, late: int,
             news: bool) -> float | None:
        cash = obs.balance
        if self.owned(obs) == 0:
            if self._progress(obs) < self.must_win_from:
                if plan["early"] and late == FINAL and self._quality(obs, rnd) >= TOP_STORE:
                    return cash * plan["share"]
                return None
            if plan["opens"] and plan["bids"] == 0 and self._at(late, self._open_slot(obs)):
                return 0.494 * cash
            if self._at(late, LATE if plan["opens"] else FINAL):
                return min(0.8 * cash, max(0.494 * cash, math.ceil(rnd.high_bid * 1.38) + 1))
            return None
        if not plan["keen"] or not self._at(late, plan["slot"]):
            return None
        if self._rounds_left(obs) <= 2:
            return 0.7 * cash
        if rnd.high_bid >= 0.1 * cash:
            amount = math.ceil(rnd.high_bid * 1.18)
            return amount if amount <= 0.36 * cash else None
        return cash * (plan["lowball"] if plan["low"] else plan["second"])


    def _level(self, obs: Observation, store_id: int) -> float:
        """27 until tick ~160 of 500, then +1 per 23 ticks to 41; 40 as soon as the rating is at the
        maximum. The ramp is by time, not by rating: in game 13 the ratings were 3.2-3.7 at tick
        300 and the prices the same as in game 12 (ratings 4.4-5.0)."""
        level = min(self.top, self.base + max(0.0, (self._elapsed(obs) - self.ramp_from) / self.ramp_every))
        store = obs.stores.get(store_id)
        if store is not None and store.rating >= obs.params.max_rating - 0.01:
            level = max(level, 40.0)
        return level


class Diana1(_Diana):
    name = "real_diana1"
    description = "Real field, Diana 1: no bid until the middle of the auction, then up to 80% of cash; price 27 until the rating is high"


class Diana2(_Diana):
    name = "real_diana2"
    description = "Real field, Diana 2: 65-85% of cash on a top store from the first rounds; price 27 until the rating is high, +1 at the cheapest suppliers"
    early = 0.4


class Diana3(_Diana):
    name = "real_diana3"
    description = "Real field, Diana 3: like Diana 1, a second store for a third of what is left"


class _Stefan(_RatingShop):
    """One sealed bid in the last slice: population of the store's zones times a rate, at most a cap
    of its own. A second store after a wait of its own: the six second stores of games 7, 12 and 20
    were bought at 0.17, 0.30, 0.38, 0.78, 0.82 and 0.97 of the auction, each with the first bid it
    made after the first store (a bid of 60-89% of the rest would have been above the visible price
    of most stores before), for 60-89% of the cash left (27% once), on stores of 0.37-0.47."""

    premium = 1
    base = 29.0
    #: Share of the rounds closed before it bids for a second store, drawn once per team (None: never).
    second_from: tuple[float, float] | None = (0.15, 0.97)
    second_share = (0.6, 0.89)
    first_from = 0.0             # share of the rounds closed before it bids for a first store
    min_quality = 0.0            # first store only of this share of the best and up
    any_store = False            # bids its cap on any store of 0.35 of the best and up, not by population
    #: Its most for a first store, drawn once per team: the seven first-store bids of games 12, 13 and
    #: 20 on stores of 0.8 of the best and up, or on one-zone stores of large zones, were 69-85% of
    #: cash (69,225 77,827 81,067 73,717 85,230 78,178; 42,683 once on an ordinary store). A fixed
    #: 85-86% made every Stefan bid that on most top stores in the simulated auction.
    cap = (0.69, 0.86)

    def __init__(self, rng: random.Random) -> None:
        super().__init__(rng)
        #: Share of cash bid per unit of (population of the store's zones / population of the map):
        #: 64-88 credits per inhabitant in the six first-store bids seen in games 7, 12 and 13
        #: (all three maps have 6,701 inhabitants).
        self._rate = rng.uniform(4.26, 5.92)
        self._cap = rng.uniform(*self.cap)
        self._second_from = None if self.second_from is None else rng.uniform(*self.second_from)

    def _bid(self, obs: Observation, rnd: RoundInfo, plan: dict[str, Any], index: int, late: int,
             news: bool) -> float | None:
        if late != FINAL:
            return None
        cash = obs.balance
        if self.owned(obs) > 0:
            if self._second_from is None or self._progress(obs) < self._second_from or self._quality(obs, rnd) < 0.35:
                return None
            return cash * self.rng.uniform(*self.second_share)
        if self._progress(obs) < self.first_from or self._quality(obs, rnd) < self.min_quality:
            return None
        total = sum(z.population for z in obs.zones.values())
        here = self.round_population(obs, rnd)
        if self.any_store and total > 0 and self._quality(obs, rnd) >= 0.35:
            return self._cap * cash
        if total <= 0 or here < 1.2 * total / max(1, len(obs.zones)):
            return None
        # At most 86% of cash: in game 13 neither Stefan took the 0.99-1.0 stores sold for 88,039
        # and 91,358 although its rate per inhabitant would have bid more there.
        return min(self._cap * cash, self._rate * here / total * cash)


class Stefan1(_Stefan):
    name = "real_stefan1"
    description = "Real field, Stefan 1: one sealed bid 110 ms before the end on a top store, by the zones' population; 60-89% of the rest for a second store"
    min_quality = 0.75           # its three first stores (games 7, 12, 20): 1.0, 0.90 and 0.80 two-zone stores


class Stefan2(_Stefan):
    name = "real_stefan2"
    description = "Real field, Stefan 2: the same sealed bidder with its own rate per inhabitant"


class Stefan2g20(_Stefan):
    """Stefan 2 as it played game 20: no accepted bid before round 30 (a bid at its rate on any of
    the 29 stores before would have been above the visible price on most of them), then 78,178 on a
    0.39 store and 5,935 for a second."""

    name = "real_stefan2_20"
    description = "Real field, Stefan 2 (game 20): the sealed bidder, silent until 70% of the rounds are closed, then on the first store"
    first_from = 0.7
    any_store = True             # its 78,178 went to a 0.39 one-zone store, the first after round 29


class _Ioan(_RealTeam):
    """One bid 250-420 ms before the end; follows the visible price for a second good store."""

    premium = 1
    premium_from = 0.7
    eager = True                 # bids for a good first store from the first rounds
    lowball = False              # offers a little for a second, ordinary store
    shift = 0.0                  # credits added to the price path

    def _wake(self, index: int, late: int) -> bool:
        return late == LATE

    def _draw(self, obs: Observation, rnd: RoundInfo) -> dict[str, Any]:
        r = self.rng
        return {"slot": LATE if r.random() < 0.4 else FINAL, "share": r.uniform(0.585, 0.60),
                "low": r.uniform(0.08, 0.26), "keen": r.random() < 0.5}

    def _bid(self, obs: Observation, rnd: RoundInfo, plan: dict[str, Any], index: int, late: int,
             news: bool) -> float | None:
        cash = obs.balance
        quality = self._quality(obs, rnd)
        if self.owned(obs) == 0:
            if self._rounds_left(obs) <= math.ceil(0.15 * len(obs.stores)):
                return 0.654 * cash if self._at(late, LATE) else None
            if self.eager and quality >= 0.8 and self._at(late, plan["slot"]):
                return cash * plan["share"]
            return None
        if late != FINAL:
            return None
        if quality >= 0.8:
            amount = math.ceil(rnd.high_bid * 1.158)
            return amount if rnd.high_bid > 0 and amount <= 0.5 * cash else None
        return cash * plan["low"] if self.lowball and plan["keen"] else None

    def _level(self, obs: Observation, store_id: int) -> float:
        store = obs.stores.get(store_id)
        rating = store.rating if store is not None else obs.params.initial_rating
        if rating >= 4.97:
            return 40.0 + self.shift
        if rating >= 4.9:
            return 39.0 + self.shift
        return min(35.0, 28.0 + round(4.4 * max(0.0, rating - 3.2))) + self.shift


class Ioan1(_Ioan):
    name = "real_ioan1"
    description = "Real field, Ioan 1: 59% of cash on a good store 300 ms before the end, 16% over the visible price for a second; price 28 rising with its rating"
    most_room = True             # game 12: 96% of its units from the 21-credit suppliers of Sunday40 (the largest)


class Ioan1g7(_Ioan):
    name = "real_ioan1_7"
    description = "Real field, Ioan 1 as in game 7: the same bids; the cheapest suppliers at 2 over list"
    premium = 2
    premium_from = 0.0


class Ioan2(_Ioan):
    name = "real_ioan2"
    description = "Real field, Ioan 2: waits for the last rounds, then 65% of cash on anything; offers little for a second store"
    eager = False
    lowball = True
    premium = 2
    premium_from = 0.25
    shift = 2.0


# ====================================================================== Octabot


class _Octabot(_RealTeam):
    """Two steps over the visible price at the end of the round, under a cap on cash."""

    roll = False
    max_duration = 28
    cash_cap = 0.462
    most_room = True             # 92% of its units from the 21-credit suppliers of Sunday40 (the largest)

    def _wake(self, index: int, late: int) -> bool:
        return late == EARLY_LATE

    def _draw(self, obs: Observation, rnd: RoundInfo) -> dict[str, Any]:
        return {"first": self.rng.uniform(1.03, 1.07), "second": self.rng.uniform(1.15, 1.23)}

    def _bid(self, obs: Observation, rnd: RoundInfo, plan: dict[str, Any], index: int, late: int,
             news: bool) -> float | None:
        if self.owned(obs) > 0 and self._quality(obs, rnd) < 0.5:
            return None
        cap = obs.balance * self.cash_cap
        floor = 53 * self._cash_scale(obs)
        if self._slice is not None and late == EARLY_LATE:
            amount = max(floor, math.ceil(rnd.high_bid * plan["first"]), rnd.high_bid + 3)
            return amount if amount <= cap else None
        if late == FINAL and (plan["bids"] > 0 or self._slice is None):
            return min(cap, max(floor, math.ceil(rnd.high_bid * plan["second"])))
        return None

    def _level(self, obs: Observation, store_id: int) -> float:
        return 36.0 if self._elapsed(obs) < 0.7 else 40.0


class Octabot3(_Octabot):
    name = "real_octabot3"
    description = "Real field, Octabot 3: +5% at 750 ms and +15-23% at 200 ms before the end, at most 46% of cash; price 36-40, dearer suppliers, no rolling"


class Octabot4(_Octabot):
    name = "real_octabot4"
    description = "Real field, Octabot 4: the same with a cap of 48% of cash"
    cash_cap = 0.48


# ====================================================================== the five that stopped at tick 235


class _Halting(_RealTeam):
    """The five teams of one author. In game 12 they all stopped acting at about tick 235 of 500
    (contracts ran out, shelves emptied, ratings fell to the minimum); in game 7 they played on."""

    roll = False
    stop_at: float | None = 0.47
    price = 31.0

    def _level(self, obs: Observation, store_id: int) -> float:
        return self.price


class RivalLeader(_Halting):
    """An anchor of 30% of its cap as the round opens; the cap if anyone bids in the last second."""

    name = "real_rival_leader"
    description = "Real field, Rival Leader: anchor bid of 30% of its cap at 0.3 s, the cap when someone bids in the last second; cheap, short contracts; stops at tick 235"
    premium = 1
    max_duration = 10
    buffer = 1.15
    blind_orders = True
    price = 29.0

    def _wake(self, index: int, late: int) -> bool:
        return index == 1

    def _draw(self, obs: Observation, rnd: RoundInfo) -> dict[str, Any]:
        k = self._cash_scale(obs)
        nominal = self._nominal(obs, rnd.zone_names)
        cap = None
        if self._shares_zone(obs, rnd):
            cap = None
        elif self._quality(obs, rnd) >= GOOD_STORE:
            cap = min(58_000.0, 229.5 * nominal) * k if self.owned(obs) == 0 else obs.balance - 10_000 * k
        elif self.owned(obs) > 0:
            cap = 5_000 * k if self._progress(obs) < 0.55 else min(14_000.0, 100.0 * nominal) * k
        return {"cap": cap}

    def _bid(self, obs: Observation, rnd: RoundInfo, plan: dict[str, Any], index: int, late: int,
             news: bool) -> float | None:
        cap = plan["cap"]
        if cap is None or cap <= rnd.high_bid:
            return None
        if plan["bids"] == 0 and (index == 1 or (self._slice is None and index == 0)):
            return 0.3 * cap
        if late <= self._window(obs, 3) and news:
            return cap
        return None


class _Reactor(_Halting):
    """Opens unopened stores with 50 credits; raises over a bid that arrives late in the round."""

    raise_by = (1.16, 1.16)      # factor over the visible price
    step = 58                    # ... and at least this many credits
    interest = 0.5               # chance to answer late bids in a round
    opens = 0.4                  # chance to open a store nobody has bid on
    first_cap = 0.65             # of cash, without a store
    second_cap = 0.61            # of cash, with one

    def _wake(self, index: int, late: int) -> bool:
        return index == 1

    def _draw(self, obs: Observation, rnd: RoundInfo) -> dict[str, Any]:
        r = self.rng
        return {"keen": r.random() < self.interest, "opens": r.random() < self.opens,
                "raise": r.uniform(*self.raise_by), "answered": False}

    def _bid(self, obs: Observation, rnd: RoundInfo, plan: dict[str, Any], index: int, late: int,
             news: bool) -> float | None:
        k = self._cash_scale(obs)
        if rnd.high_bid == 0:
            first_look = index == 1 or (self._slice is None and index == 0)
            return 50 * k if plan["opens"] and plan["bids"] == 0 and first_look else None
        if not (news and plan["keen"]) or plan["answered"] or late > self._window(obs, 6):
            return None
        amount = max(math.ceil(rnd.high_bid * plan["raise"]), rnd.high_bid + self.step * k)
        if amount > obs.balance * (self.first_cap if self.owned(obs) == 0 else self.second_cap):
            return None
        plan["answered"] = True
        return amount


class QJumper(_Reactor):
    name = "real_q_jumper"
    description = "Real field, Q Jumper: 16% over late bids up to 65% of cash; 3 credits over list at suppliers; stops at tick 235"
    interest = 0.55
    premium = 3
    roll = True
    max_duration = 45
    price = 33.0


class Echipa13(_Reactor):
    name = "real_echipa13"
    description = "Real field, Echipa 13: 2-12% over late bids up to 65% of cash; list-price long contracts; stops at tick 235"
    raise_by = (1.02, 1.12)
    step = 55
    interest = 0.45
    max_duration = 44
    price = 32.0


class Sniper(_Reactor):
    name = "real_sniper"
    description = "Real field, Sniper: 8% over late bids now and then; short contracts ordered blind; stops at tick 235"
    raise_by = (1.08, 1.08)
    step = 54
    interest = 0.25
    max_duration = 11
    buffer = 1.3
    blind_orders = True
    price = 31.0


class Echipa14(_Reactor):
    name = "real_echipa14"
    description = "Real field, Echipa 14: only the 50-credit opening and raises of 54 credits; short contracts ordered blind; stops at tick 235"
    raise_by = (1.0, 1.0)
    step = 54
    interest = 0.6
    first_cap = 0.0011
    second_cap = 0.0011
    max_duration = 9
    buffer = 1.45
    blind_orders = True
    price = 30.0


# ====================================================================== the kinds of games 7, 13 and 17
# Seconds are within the real 10 s round; with 40 slices of 250 ms, a bid at 9.0-9.25 s is three
# slices before the last (``late`` = 3), 8.5 s five, 8.0 s seven.


class Andrei(_Ladder):
    """The Andrei ladder of games 13 and 17 (Andrei, alpha): the game-12 ladder with higher caps on
    the first store. The opening bid is cap / 18, so every opening gives the cap of its round
    (experiments/realfield/ladder_caps.py). Its 9 first-store openings: 0.73-0.91 of cash on two-zone
    stores of 0.78 of the best and up (0.83 0.82 0.73 0.90 0.91 / 0.86 0.91), 0.31-0.39 on a 0.67
    store and in round 2. (The pooled fit with kappa of game 20, 0.851 q^2.45 left^-0.40, sd 0.26,
    clipped at 0.91, gave caps of 0.91 on most top stores: in the simulated auction Andrei then took
    a top store by round 18 on average, against round 28 in game 13.) For a second store 0.74-0.81
    of cash late in the auction, 0.2-0.5 in its middle."""

    name = "real_andrei"
    description = "Real field, Andrei (games 13, 17, 20): open ladder to 0.85 q^2.45 of cash on a first store, up to 81% for a second; price 31 rising to 40"
    join = 1.0
    open_first = 1.0
    second_join = 0.75
    second_max = 0.81
    late_level = ((0.75, 36.0), (0.85, 39.0), (0.95, 40.0))

    def _draw(self, obs: Observation, rnd: RoundInfo) -> dict[str, Any]:
        """The second store comes late: of its 15 second-store openings (Andrei 13, alpha 17, kappa 20)
        the five before 0.65 of the auction had caps of 0.20-0.53 of cash and came in about one round
        in ten (alpha bid in 3 of the 24 rounds between its first store and round 34, kappa in 1 of 20);
        from 0.65 on, 0.74-0.81 (one 0.42) in most rounds."""
        if self.owned(obs) == 0:
            return super()._draw(obs, rnd)
        r, late = self.rng, self._progress(obs) >= 0.65
        cap = None
        if r.random() < (self.second_join if late else 0.1):
            cap = obs.balance * (r.uniform(0.74, 0.81) if late else r.uniform(0.2, 0.53))
        return {"cap": cap, "open": r.random() < self.open_first, "answers": 0}

    def _first_cap(self, obs: Observation, quality: float, progress: float) -> float | None:
        # 12 of its 13 first-store openings were on two-zone stores (quality 0.67 and up; one-zone
        # stores are at most 0.61 of the best on these maps).
        if quality < 0.62:
            return None
        if quality >= 0.75 and progress >= 0.05:
            return obs.balance * self.rng.uniform(0.73, 0.91)
        return obs.balance * self.rng.uniform(0.30, 0.40)


class Kappa(Andrei):
    """kappa (game 20), the Andrei ladder with lower caps: 0.74-0.77 of cash on the two-zone stores
    of 0.79-0.89 (openings of rounds 8, 11, 12; 74,619 and 75,687 reached in rounds 1 and 10), all
    lost to late bids; 0.14 on a one-zone store from a third of the auction (won, 14,342); then the
    Andrei second-store caps (0.81 of cash on three late openings)."""

    name = "real_kappa"
    description = "Real field, kappa (game 20): the Andrei ladder to 73-78% of cash on two-zone stores, 14% on a one-zone store from round 14"

    def _first_cap(self, obs: Observation, quality: float, progress: float) -> float | None:
        if quality >= 0.78:
            return obs.balance * self.rng.uniform(0.73, 0.78)
        if progress >= 0.33 and quality >= 0.45:
            return obs.balance * 0.14
        return None


class _DianaTop(_Diana):
    """Diana as in games 13, 17 and 20: the bulk of the cash on one of the best stores in a sealed
    bid 0.1-1.1 s before the end (85-93% of cash before the middle of the auction, 66-82% after it,
    with or without a cheap store in hand); now and then a small bid on an ordinary store before (a
    store for 4 to 7,430); with the top store in hand, a second one for 27-32% of what is left.

    Which top store. Game 13 shows a rule: the three Dianas bid on the stores of 0.88 of the best
    and up from the first round (they let the 0.84 and 0.80 stores of rounds 2 and 16 pass and took
    the 0.99-1.0 stores of rounds 9, 10 and 20). Games 17 and 20 do not: their Dianas let top stores
    pass that they would have won (0.95 in round 9 of game 17; 0.80-0.81 in rounds 11 and 22 of game
    20, where a bid of theirs would have been above the visible price and logged) and took others,
    some late. What the logs give is where each started: 0 (Diana 2 of game 20, Diana 3 of game 17),
    0.2-0.6, 0.2-0.82, and 0.53-0.85 twice; and where they ended up: their top store at 0.17, 0.60,
    0.85 (game 17), 0.23, 0.85, 0.95 (game 20) of the auction. So for the Dianas of games 17 and 20
    the choice is a distribution, not a rule: each starts at once with probability 1/3, else at a
    point drawn uniformly in 0.3-0.85 of the rounds, and from then on bids on every store of at least
    0.8 of the best (0.7 from 80% of the rounds). In the simulated auctions of games 17 and 20 (real
    order of the stores) they then take their top store at 0.5-0.6 of the auction on average (real
    0.54 and 0.67), and 99-100% of them get one (real: all six)."""

    premium_above_cheapest = True  # game 13: list at the cheapest supplier, +1 at the next level
    start_duration = 3
    small = (0.005, 0.07)        # share of cash of a small bid on an ordinary store, before a top store
    early_small: tuple[float, float] | None = None  # ... before 15% of the rounds (log-uniform)
    probe_chance = 0.3           # ... and the chance to make one in a round
    early_top = (0.85, 0.93)     # share of cash on a top store before the middle of the auction
    late_top = (0.66, 0.82)      # ... after it
    start_now = 0.0              # chance to bid on top stores from the first round
    start = (0.0, 0.0)           # ... else from this share of the rounds closed (drawn once)
    top_from = TOP_STORE         # a top store is one of at least this share of the best store
    #: When in the round the 15 accepted top-store bids came: 4 in the last 250 ms, 5 at 9.5-9.75 s,
    #: 2 at 9.25-9.5 s, 3 at 9.0-9.25 s, 1 at 8.9 s.
    slots = (FINAL,) * 4 + (LATE,) * 5 + (EARLY_LATE,) * 2 + (3,) * 3 + (4,)

    def __init__(self, rng: random.Random) -> None:
        super().__init__(rng)
        self._start = 0.0 if rng.random() < self.start_now else rng.uniform(*self.start)

    def _wake(self, index: int, late: int) -> bool:
        return late <= 4

    def _draw(self, obs: Observation, rnd: RoundInfo) -> dict[str, Any]:
        r = self.rng
        return {"slot": r.choice(self.slots), "top": r.uniform(*self.early_top), "late_top": r.uniform(*self.late_top),
                "probe": r.random() < self.probe_chance,
                "small": (math.exp(r.uniform(*map(math.log, self.early_small)))
                          if self.early_small and self._progress(obs) < 0.15 else r.uniform(*self.small)),
                "keen": r.random() < 0.8, "second": r.uniform(0.275, 0.317), "probe_slot": r.choice((LATE, 3, 4))}

    def _has_top(self, obs: Observation) -> bool:
        names = {z.id: z.name for z in obs.zones.values()}
        best = self._best or 0.0
        return any(best > 0 and self._nominal(obs, [names[z] for z in (obs.stores[sid].zone_ids or ()) if z in names])
                   >= 0.7 * best for sid in obs.my_store_ids if sid in obs.stores)

    def _bid(self, obs: Observation, rnd: RoundInfo, plan: dict[str, Any], index: int, late: int,
             news: bool) -> float | None:
        cash = obs.balance
        quality = self._quality(obs, rnd)
        owned = self.owned(obs)
        if not self._has_top(obs):
            # Near the end of the auction without a top store it takes the best two-zone store left
            # (Diana 1, game 17: 67,642 on a 0.75 store in round 35).
            progress = self._progress(obs)
            wanted = self.top_from if progress < 0.8 else 0.7
            if progress >= self._start and quality >= wanted and self._at(late, plan["slot"]):
                return cash * (plan["top"] if progress < 0.5 else plan["late_top"])
            if owned == 0 and self._rounds_left(obs) <= 3:
                return 0.7 * cash if self._at(late, LATE) else None
            if owned == 0 and 0.25 <= quality < GOOD_STORE and plan["probe"] and self._at(late, self._window(obs, plan["probe_slot"])):
                return cash * plan["small"]
            return None
        if quality >= 0.34 and plan["keen"] and self._at(late, plan["slot"]):
            return cash * plan["second"]
        return None


class Diana13(_DianaTop):
    name = "real_diana13"
    description = "Real field, Diana (game 13): 85-93% of cash on a top store at 8.9-9.9 s (66-82% late), a second for 30% of the rest; price 27 then a time ramp to 41"


class Diana17(_DianaTop):
    name = "real_diana17"
    description = "Real field, Diana (games 17, 20): 6-17% of cash on ordinary stores, 66-93% on a top store; list price at the cheapest suppliers only"
    premium = 0
    #: The 25 small bids of games 17 and 20: before 15% of the rounds 0.004-0.9% of cash (11 bids: 4 to
    #: 923 credits), afterwards 3.6-17% (13 bids; one of 40%).
    small = (0.035, 0.17)
    early_small = (0.00004, 0.009)
    probe_chance = 0.5
    start_now = 1 / 3
    start = (0.3, 0.85)
    top_from = 0.8


class Stefan13(_Stefan):
    name = "real_stefan13"
    description = "Real field, Stefan (games 13, 20): one sealed bid 50 ms before the end on a top store, by the zones' population, one store only; price by rating"
    second_from = None
    min_quality = 0.75           # its three stores (games 13, 20): 0.84, 0.80 and 0.88 two-zone stores


class FixedBidder(_RealTeam):
    """Fennel House (game 7), Bot 2 (13), gamma (17): exactly 35,750 at 9.0 s in every round from
    round 18 until it owns a store, then exactly 25,700 from round 27, whatever the store."""

    name = "real_fixed35"
    description = "Real field, Bot 2 / Fennel House: 35,750 at 9.0 s from round 18, then 25,700 from round 27; price 33 rising late, +1 offers, no rolling"
    premium = 1
    roll = False
    start_duration = 8

    def _wake(self, index: int, late: int) -> bool:
        return late == 3

    def _bid(self, obs: Observation, rnd: RoundInfo, plan: dict[str, Any], index: int, late: int,
             news: bool) -> float | None:
        if not self._at(late, self._window(obs, 3)):
            return None
        k, progress = self._cash_scale(obs), self._progress(obs)
        if self.owned(obs) == 0:
            return 35_750 * k if progress >= 17 / 40 else None
        return 25_700 * k if progress >= 26 / 40 else None

    def _level(self, obs: Observation, store_id: int) -> float:
        elapsed = self._elapsed(obs)
        return 39.5 if elapsed >= 0.88 else 33.0 + max(0, math.floor((elapsed - 0.35) / 0.1))


class Bot3(_RealTeam):
    """Mace House (game 7), Bot 3 (13), pi (17): 70,000 at 9.66 s on two-zone stores (refused
    wherever the visible bid is higher, so it is seen only where it won), on the larger one-zone
    stores late in the auction; then 70% of the 30,000 left."""

    name = "real_bot3"
    description = "Real field, Bot 3 / Mace House: 70,000 at 9.66 s on two-zone stores, then 70% of the rest; price 32 rising late, 8-24-tick contracts"
    roll = False
    start_duration = 8
    max_duration = 24

    def _wake(self, index: int, late: int) -> bool:
        return late == LATE

    def _bid(self, obs: Observation, rnd: RoundInfo, plan: dict[str, Any], index: int, late: int,
             news: bool) -> float | None:
        if not self._at(late, LATE):
            return None
        quality = self._quality(obs, rnd)
        if self.owned(obs) == 0:
            # One-zone stores from round 33 of 40 on (game 13: its 70,000 would have been visible
            # over the 14,942 of round 31, where it did not bid).
            if len(rnd.zone_names) >= 2 or (self._progress(obs) >= 0.77 and quality >= FAIR_STORE):
                return 70_000 * self._cash_scale(obs)
            return None
        return 0.7 * obs.balance if quality >= FAIR_STORE else None

    def _level(self, obs: Observation, store_id: int) -> float:
        elapsed = self._elapsed(obs)
        return 39.5 if elapsed >= 0.88 else 32.0 + (elapsed >= 0.5) + (elapsed >= 0.6)


class _Ladder200(_RealTeam):
    """Bot 4 / Bot 6 (game 13), omega (17): opens 200 at 0.1 s on every store of 0.47 of the best
    and up, answers each rival bid by x1.28-1.42 (at least +200) up to a fixed cap; flat price."""

    roll = False
    start_duration = 8
    first_cap = 65_000           # credits (practice cash 100,000)
    second_share = 0.5           # of cash, for the second store
    flat = 32.0
    final = 49.0                 # price from 90% of the game

    def _wake(self, index: int, late: int) -> bool:
        return index == 0

    one_zone_from = 0.0          # share of the rounds closed from which it also ladders on one-zone stores

    def _draw(self, obs: Observation, rnd: RoundInfo) -> dict[str, Any]:
        fair = self._quality(obs, rnd) >= FAIR_STORE
        wanted = len(rnd.zone_names) >= 2 or (fair and self._progress(obs) >= self.one_zone_from)
        join = fair and wanted and self.rng.random() < 0.85
        cap = (self.first_cap * self._cash_scale(obs) if self.owned(obs) == 0 else self.second_share * obs.balance)
        return {"cap": cap if join else None}

    def _bid(self, obs: Observation, rnd: RoundInfo, plan: dict[str, Any], index: int, late: int,
             news: bool) -> float | None:
        cap, k = plan["cap"], self._cash_scale(obs)
        if cap is None or rnd.high_bid >= cap or late == FINAL:
            return None
        if rnd.high_bid == 0:
            return 200 * k if index <= 2 and plan["bids"] == 0 else None
        if not news:
            return None
        return min(cap, max(math.ceil(rnd.high_bid * self.rng.uniform(1.28, 1.42)), rnd.high_bid + 200 * k))

    def _level(self, obs: Observation, store_id: int) -> float:
        return self.final if self._elapsed(obs) >= 0.9 else self.flat


class Bot4(_Ladder200):
    name = "real_bot4"
    description = "Real field, Bot 4 / omega: ladder from 200 by x1.3-1.4 to 65,000, half of the rest for a second store; price 32, 49 at the end"
    max_duration = 20
    one_zone_from = 0.77         # game 13: one-zone stores of 170-180 customers in rounds 33-34 only (not 31); game 17: none


class Bot6(_Ladder200):
    name = "real_bot6"
    description = "Real field, Bot 6: ladder from 200 to 55,000, half of the rest for a second store; sells at its cost (25) all game, 8-tick contracts"
    first_cap = 55_000           # (second store: 22,500 = half of the 45,000 left, as Bot 4's 17,500 of 35,000)
    max_duration = 8
    flat = 25.0
    final = 25.0


class Bot5(_RealTeam):
    """Bot 5 (game 13): 76,000 at 8.5 s on two-zone stores, then 12% of the rest at 8.5 s."""

    name = "real_bot5"
    description = "Real field, Bot 5: 76,000 at 8.5 s on two-zone stores, then 12% of the rest; price 31, 8-tick contracts"
    roll = False
    start_duration = 8
    max_duration = 8

    def _wake(self, index: int, late: int) -> bool:
        return late == 5

    def _bid(self, obs: Observation, rnd: RoundInfo, plan: dict[str, Any], index: int, late: int,
             news: bool) -> float | None:
        if not self._at(late, self._window(obs, 5)):
            return None
        if self.owned(obs) == 0:
            return 76_000 * self._cash_scale(obs) if len(rnd.zone_names) >= 2 else None
        return 0.12 * obs.balance

    def _level(self, obs: Observation, store_id: int) -> float:
        elapsed = self._elapsed(obs)
        return 37.5 if elapsed >= 0.9 else 31.0 + (elapsed >= 0.6)


class Bot7(_RealTeam):
    """Bot 7 (game 13): a ladder from 500 by x1.35 of the visible bid to 38,457 in two thirds of the
    rounds of stores of 0.5 of the best and up; won the last two rounds at 21,542 and never supplied them."""

    name = "real_bot7"
    description = "Real field, Bot 7: ladder from 500 to 38,457, never supplies its stores (they fall to rating 0.5)"

    def _wake(self, index: int, late: int) -> bool:
        return index == 0

    def _draw(self, obs: Observation, rnd: RoundInfo) -> dict[str, Any]:
        # game 13: it joined 8 of the 12 stores of 0.5 of the best and up, none of the seven of 0.47-0.49
        join = self._quality(obs, rnd) >= 0.5 and self.rng.random() < 0.67
        return {"cap": 38_457 * self._cash_scale(obs) if join else None}

    def _bid(self, obs: Observation, rnd: RoundInfo, plan: dict[str, Any], index: int, late: int,
             news: bool) -> float | None:
        cap, k = plan["cap"], self._cash_scale(obs)
        if cap is None or rnd.high_bid >= cap or late == FINAL:
            return None
        if rnd.high_bid == 0:
            return 500 * k if index <= 2 and plan["bids"] == 0 else None
        return min(cap, max(math.ceil(rnd.high_bid * 1.35), rnd.high_bid + 500 * k)) if news else None

    def playing_actions(self, obs: Observation) -> Sequence[Action]:
        return []


class Bot8(_RealTeam):
    """Bot 8 (game 13), Sumac House (7): one bid at 8.0-8.5 s of 36-46% of cash on a one-zone store
    of 0.4 of the best and up, then about 10% of the rest at 9.0 s; price 30 rising from tick 100."""

    name = "real_bot8"
    description = "Real field, Bot 8 / Sumac House: 36-46% of cash at 8-8.5 s, then 10% of the rest; 3-tick contracts first, 40-tick rolled; price 30 to 40"
    start_duration = 3
    max_duration = 40

    def _wake(self, index: int, late: int) -> bool:
        return late in (3, 5, 7)

    def _draw(self, obs: Observation, rnd: RoundInfo) -> dict[str, Any]:
        r = self.rng
        # keen: game 13, it bid on both one-zone stores of 0.4 and up before its first store (rounds 1, 5)
        return {"keen": r.random() < 0.8, "share": r.uniform(0.36, 0.46), "slot": r.choice((5, 7)),
                "second": r.uniform(0.08, 0.12)}

    def _bid(self, obs: Observation, rnd: RoundInfo, plan: dict[str, Any], index: int, late: int,
             news: bool) -> float | None:
        if self.owned(obs) == 0:
            fits = len(rnd.zone_names) == 1 and self._quality(obs, rnd) >= 0.4
            if fits and plan["keen"] and self._at(late, self._window(obs, plan["slot"])):
                return plan["share"] * obs.balance
            return None
        return plan["second"] * obs.balance if plan["keen"] and self._at(late, self._window(obs, 3)) else None

    def _level(self, obs: Observation, store_id: int) -> float:
        return min(40.0, 30.0 + max(0.0, (self._elapsed(obs) - 0.2) / 0.07))


class Sumac(Bot8):
    """Sumac House (game 7), the Bot 8 author's bot of the day before: 54-66 thousand at 8.0-9.0 s on
    two-zone stores, then 70% of the rest on a one-zone store of 0.45 of the best and up (27,592)."""

    name = "real_sumac"
    description = "Real field, Sumac House (game 7): 54-66% of cash at 8-9 s on two-zone stores, then 70% of the rest; Bot 8's shop"

    def _draw(self, obs: Observation, rnd: RoundInfo) -> dict[str, Any]:
        r = self.rng
        return {"keen": r.random() < 0.6, "share": r.uniform(0.54, 0.66), "slot": r.choice((3, 5, 7)), "second": 0.7}

    def _bid(self, obs: Observation, rnd: RoundInfo, plan: dict[str, Any], index: int, late: int,
             news: bool) -> float | None:
        if not plan["keen"] or not self._at(late, self._window(obs, plan["slot"])):
            return None
        if self.owned(obs) == 0:
            return plan["share"] * obs.balance if len(rnd.zone_names) >= 2 else None
        return plan["second"] * obs.balance if self._quality(obs, rnd) >= 0.45 else None


class Erikobot(_Octabot):
    """Erikobot-1/-2 (games 13, 17, 20), the Octabot author's later bot: 2 credits at 9.2 s on a
    store nobody bid more than 1 on; else x1.01-1.10 of the visible bid at 9.2-9.5 s and x1.01-1.28
    at 9.8 s, on about two stores in five of 0.45 of the best and up and on no smaller one: 11 of its 12
    priced bids in six Erikobot-games were on such stores (0.46-0.61 one-zone, 0.70-0.89 two-zone), on
    about 2 of every 5 of them where a bid of its would have been logged (both Erikobots bid in round 17 of
    game 13, Erikobot-2 in round 22). Its cap is high: 92,000 over 84,863 in round 1 of game 20 (x1.08),
    77,000 over 76,000 in game 13 (lost to a later 77,827), 71,613 on a one-zone store; so 75-93% of
    cash for a first store, a third of the rest for a second (19,081 of 85,851 won, 28,251 of 86,010
    and 8,192 of 28,387 lost). (The earlier clone bid on four stores in ten of any size and bought by
    round 6, against round 15 in the games.)"""

    name = "real_erikobot"
    description = "Real field, Erikobot: two late steps over the visible bid on 2 in 5 stores of 0.45+, up to 75-93% of cash; 2 credits on unbid stores; 3- then 30-tick contracts; price 32 to 39 late"
    start_duration = 3
    max_duration = 30

    def _draw(self, obs: Observation, rnd: RoundInfo) -> dict[str, Any]:
        r = self.rng
        # Keen on two stores in five of 0.45 of the best and up, never on smaller ones (but for the 2s).
        return {"first": r.uniform(1.01, 1.10), "second": r.uniform(1.01, 1.28),
                "keen": self._quality(obs, rnd) >= 0.45 and r.random() < 0.4, "cap": r.uniform(0.75, 0.93)}

    def _bid(self, obs: Observation, rnd: RoundInfo, plan: dict[str, Any], index: int, late: int,
             news: bool) -> float | None:
        cap = obs.balance * (plan["cap"] if self.owned(obs) == 0 else 0.33)
        if rnd.high_bid <= 1:
            return 2 if self._at(late, EARLY_LATE) else None
        if not plan["keen"]:
            return None
        if self._slice is not None and late == EARLY_LATE:
            amount = math.ceil(rnd.high_bid * plan["first"])
            return amount if amount <= cap else None
        if late == FINAL and (plan["bids"] > 0 or self._slice is None):
            amount = math.ceil(rnd.high_bid * plan["second"])
            return amount if amount <= cap else None
        return None

    def _level(self, obs: Observation, store_id: int) -> float:
        elapsed = self._elapsed(obs)
        return 39.0 if elapsed >= 0.95 else 36.5 if elapsed >= 0.9 else 33.0 if elapsed >= 0.8 else 32.0


class Scavenger(_RatingShop):
    """Cardamom House (7), Bot 1 (13), lambda (17): 1 credit at 9.0 s on stores nobody bid on;
    x1.25-1.4 over a small visible bid at 9.5-9.75 s (up to 6% of cash). It keeps nearly all its
    cash. Price 27 until its rating is high; 49-tick contracts from the start, never cancelled."""

    name = "real_scavenger"
    description = "Real field, Bot 1 / Cardamom House: 1 credit on unbid stores, nibbles over small bids; keeps its cash; 49-tick contracts"
    base = 27.0
    lift_from = 4.3
    peak = 31.0
    top = 39.5
    premium = 1
    premium_from = 0.7
    roll = False
    start_duration = 20
    max_duration = 49

    def _wake(self, index: int, late: int) -> bool:
        return late in (LATE, 3)

    def _draw(self, obs: Observation, rnd: RoundInfo) -> dict[str, Any]:
        return {"factor": self.rng.uniform(1.25, 1.4)}

    def _bid(self, obs: Observation, rnd: RoundInfo, plan: dict[str, Any], index: int, late: int,
             news: bool) -> float | None:
        cash = obs.balance
        if self._at(late, self._window(obs, 3)):
            if rnd.high_bid == 0:
                return 1
            return rnd.high_bid + 3 if rnd.high_bid <= 0.002 * cash else None
        if self._at(late, LATE) and rnd.high_bid > 0:
            amount = math.ceil(rnd.high_bid * plan["factor"])
            return amount if amount <= 0.06 * cash else None
        return None


class _Answerer(_RealTeam):
    """The five of one author as they played in games 13 and 17: a 50 opener on unopened stores,
    then every rival bid answered by x1.08-1.3 up to a cap that falls steeply with the store's
    quality; with a store in hand, small raises only. Shop: 31 for the first 50 ticks, 27 until the
    rating is high, then up to 40."""

    raise_by = (1.08, 1.3)
    opens = 0.6
    top_cap = 0.8                # of cash, on a store of 0.84 of the best and up
    power = 6.0                  # the cap falls as (quality / 0.84) ** power below that
    floor_cap = 0.0              # ... but never below this share of cash
    second_cap = 0.006
    start_duration = 6

    def _wake(self, index: int, late: int) -> bool:
        return index == 1

    def _draw(self, obs: Observation, rnd: RoundInfo) -> dict[str, Any]:
        quality = self._quality(obs, rnd)
        share = self.second_cap if self.owned(obs) else max(self.floor_cap, self.top_cap * min(1.0, quality / 0.84) ** self.power)
        return {"cap": max(400 * self._cash_scale(obs), share * obs.balance), "opens": self.rng.random() < self.opens}

    def _bid(self, obs: Observation, rnd: RoundInfo, plan: dict[str, Any], index: int, late: int,
             news: bool) -> float | None:
        k = self._cash_scale(obs)
        if rnd.high_bid == 0:
            first_look = index <= 1 or self._slice is None
            return 50 * k if plan["opens"] and plan["bids"] == 0 and first_look else None
        if not news or late == FINAL:
            return None
        amount = max(math.ceil(rnd.high_bid * self.rng.uniform(*self.raise_by)), rnd.high_bid + 54 * k)
        return amount if amount <= plan["cap"] else None

    def _level(self, obs: Observation, store_id: int) -> float:
        if self._elapsed(obs) < 0.1:
            return 31.0
        store = obs.stores.get(store_id)
        rating = store.rating if store is not None else obs.params.initial_rating
        if rating < 4.3:
            return 27.0
        return self._at_top(obs, store_id, min(34.0, 27.0 + math.ceil((rating - 4.3) * 10)), 40.0, 8)


class Echipa13g(_Answerer):
    """Echipa 13 of games 13, 17 and 20: answers every rival bid up to 60-84% of cash on the top
    stores (80,152 in round 2 of game 13; 72,488, 60,234, 61,654, 65,782 in game 20, all lost to late
    sealed bids; 83,627 won in round 34 of game 17), little on one-zone stores until three quarters of
    the auction, then 12-20% of cash on them (11,908 won in round 31 of game 20, 19,840 lost); with
    a store, 15-37% of the rest (game 20: 13,883-32,449; game 17: 60% of 16,373)."""

    name = "real_echipa13_late"
    description = "Real field, Echipa 13 (games 13, 17, 20): 50 openers, answers by x1.1-1.3 up to 80% of cash on a top store, 12-20% on one-zone stores late, 15-37% for a second; plays to the end"

    def _draw(self, obs: Observation, rnd: RoundInfo) -> dict[str, Any]:
        plan = super()._draw(obs, rnd)
        r, quality = self.rng, self._quality(obs, rnd)
        if self.owned(obs):
            plan["cap"] = max(plan["cap"], r.uniform(0.15, 0.37) * obs.balance) if quality >= 0.4 else plan["cap"]
        elif self._progress(obs) >= 0.75 and quality >= 0.4:
            plan["cap"] = max(plan["cap"], r.uniform(0.12, 0.2) * obs.balance)
        return plan


class Echipa13g20(Echipa13g):
    """Echipa 13 as it played game 20: before round 31 it bid only on the top two-zone stores (72,488,
    60,234, 61,654, 65,782, all lost); no opener and no raise on any one-zone store before round 30,
    where one of 50 or more would have been logged."""

    name = "real_echipa13_20"
    description = "Real field, Echipa 13 (game 20): answers up to 60-80% on top stores, one-zone stores only from three quarters of the auction"
    one_zone_from = 0.72

    def _draw(self, obs: Observation, rnd: RoundInfo) -> dict[str, Any]:
        plan = super()._draw(obs, rnd)
        if self.owned(obs) == 0 and len(rnd.zone_names) < 2 and self._progress(obs) < self.one_zone_from:
            plan["cap"], plan["opens"] = 0.0, False
        return plan


class Echipa14g(_Answerer):
    """Echipa 14 of games 13, 17 and 20: up to 60% of cash only in the first rounds (59,450 and 68,447 in
    round 1 of games 13 and 20), afterwards 50 openers and small raises (stores for 50-645)."""

    name = "real_echipa14_late"
    description = "Real field, Echipa 14 (games 13, 17, 20): answers by x1.08-1.1 up to 60% of cash in the first rounds, then only small bids; plays to the end"
    raise_by = (1.08, 1.1)
    power = 0.0
    top_cap = 0.6
    big_until = 0.05             # share of the rounds closed until which it bids big

    def _draw(self, obs: Observation, rnd: RoundInfo) -> dict[str, Any]:
        plan = super()._draw(obs, rnd)
        if self._progress(obs) >= self.big_until:
            plan["cap"] = max(400 * self._cash_scale(obs), self.second_cap * obs.balance)
        return plan


class Sniper17(_Answerer):
    """Sniper as it played game 17: opens two-zone stores with 26-32% of cash as the round begins,
    answers rival bids by x1.1-1.2 up to 57% (x1.46 once, late); with a store, 2,400 openers and
    answers by x1.5 up to 16% of cash. A Diana-like price path, 50-tick rolled contracts."""

    name = "real_sniper_late"
    description = "Real field, Sniper (game 17): opens two-zone stores at 26-32% of cash, answers by x1.1-1.2 up to 57%; plays to the end"
    raise_by = (1.1, 1.2)
    top_cap = 0.57
    power = 0.0
    second_cap = 0.16

    def _draw(self, obs: Observation, rnd: RoundInfo) -> dict[str, Any]:
        plan = super()._draw(obs, rnd)
        two_zones = len(rnd.zone_names) >= 2
        # game 17: a 0.70 two-zone store won; game 20: bids on the 0.70-0.88 two-zone stores, none on the 0.65 one.
        # Without a store in the last 15% of the rounds it takes any store of 0.4 and up (an assumption: the
        # real Sniper always had its first store by then, round 12 and round 37).
        wanted = two_zones and self._quality(obs, rnd) >= 0.68
        if self._progress(obs) >= 0.85:
            wanted = wanted or self._quality(obs, rnd) >= 0.4
        if self.owned(obs) == 0 and not wanted:
            plan["cap"] = 0
        plan["open_amount"] = (self.rng.uniform(0.26, 0.32) if two_zones else 0.05) * obs.balance
        return plan

    def _bid(self, obs: Observation, rnd: RoundInfo, plan: dict[str, Any], index: int, late: int,
             news: bool) -> float | None:
        if rnd.high_bid == 0:
            first_look = index <= 1 or self._slice is None
            return plan["open_amount"] if plan["cap"] and plan["bids"] == 0 and first_look else None
        return super()._bid(obs, rnd, plan, index, late, news)


class _Wildcard(_RealTeam):
    """Wildcard1/2 (game 17), one author: one sealed bid at 9.6-9.75 s on an ordinary store in
    about a third of the rounds (W1: 89% of cash, then 10%; W2: 34-36%, then 43%). Price 30 rising
    from tick 100 to 40; 3-tick contracts first, then 12-16, then 40-tick rolled."""

    first_share = 0.34
    second_share = 0.43
    keen_first = 0.35            # chance to bid in a round, before the first store
    start_from = 0.125           # share of the rounds closed before its first bid (W2: round 6 of game 17)
    start_duration = 3
    max_duration = 40

    def _wake(self, index: int, late: int) -> bool:
        return late == LATE

    def _draw(self, obs: Observation, rnd: RoundInfo) -> dict[str, Any]:
        return {"keen": self.rng.random() < (self.keen_first if self.owned(obs) == 0 else 0.35)}

    def _bid(self, obs: Observation, rnd: RoundInfo, plan: dict[str, Any], index: int, late: int,
             news: bool) -> float | None:
        if not plan["keen"] or not self._at(late, LATE) or self._quality(obs, rnd) < 0.35:
            return None
        if self._progress(obs) < self.start_from:
            return None
        return obs.balance * (self.first_share if self.owned(obs) == 0 else self.second_share)

    def _level(self, obs: Observation, store_id: int) -> float:
        return min(40.0, 30.0 + max(0.0, (self._elapsed(obs) - 0.2) / 0.07))


class Wildcard1(_Wildcard):
    name = "real_wildcard1"
    description = "Real field, Wildcard1: 89% of cash at 9.7 s on an ordinary store, then 10%; price 30 to 40"
    first_share = 0.89
    second_share = 0.10
    start_from = 0.425           # its first bid in round 18 of game 17


class Wildcard2(_Wildcard):
    name = "real_wildcard2"
    description = "Real field, Wildcard2: 34-36% of cash at 9.6 s on ordinary stores, then 43%; price 30 to 40"


class Wildcard2g20(_Wildcard):
    """Wildcard2 as it played game 20: its only two accepted bids, 74,357 at 9.4 s in round 21 (a
    0.50 one-zone store nobody else bid on) and 4,331 in round 23."""

    name = "real_wildcard2_20"
    description = "Real field, Wildcard2 (game 20): silent until half of the rounds, then 74% of cash at 9.4 s, then 17%; price 30 to 40"
    first_share = 0.74
    second_share = 0.17
    start_from = 0.5
    keen_first = 1.0             # it bid on the first store after its start, and on the second


class Andrei7(_Ladder):
    """Nutmeg House / Clove House (game 7), the Andrei ladder of the day before: opens with 50,
    +50 three times, then x1.35-1.41 of the visible bid at each turn, on two-zone stores only;
    in the last 1.5 s one jump to x1.26 of a late rival bid (or straight to its cap) where it had
    bid. Caps 50-54% of cash for the first store, 57-84% (rising with the round) for the second.
    Price 31 to 35 by time, no late lift."""

    name = "real_andrei7"
    description = "Real field, Nutmeg/Clove House (game 7): +50 ladder on two-zone stores, a late jump to 50-54% of cash; 57-84% for a second"
    join = 1.0
    open_first = 1.0
    second_join = 0.8
    second_base = 0.57
    second_max = 0.84
    every_store = False          # Andreea ladders on every store

    def _first_cap(self, obs: Observation, quality: float, progress: float) -> float | None:
        if quality >= 0.8:
            return obs.balance * self.rng.uniform(0.50, 0.54)
        return None

    def _bid(self, obs: Observation, rnd: RoundInfo, plan: dict[str, Any], index: int, late: int,
             news: bool) -> float | None:
        cap, k = plan["cap"], self._cash_scale(obs)
        if cap is None or rnd.high_bid >= cap:
            return None
        step = 50 * k
        if rnd.high_bid == 0:
            return step if plan["open"] and plan["bids"] == 0 and index <= 2 else None
        if late <= self._window(obs, LADDER_LATE):
            if plan["bids"] == 0 or plan.get("jumped"):
                return None
            plan["jumped"] = True
            return min(cap, max(math.ceil(rnd.high_bid * 1.26), rnd.high_bid + step))
        if not news:
            return None
        plan["answers"] += 1
        factor = 1.0 if plan["answers"] <= 3 else self.rng.uniform(1.35, 1.41)
        factor = max(factor, self._catch_up(obs) if self._slices(obs) < 20 else 1.0)
        return min(cap, max(math.ceil(rnd.high_bid * factor), rnd.high_bid + step))


class Andreea(Andrei7):
    name = "real_andreea"
    description = "Real field, Andreea (game 7): the +50 ladder on every store (1-6% of cash on one-zone stores, 35-45% on two-zone ones, 60-68% late)"

    def _first_cap(self, obs: Observation, quality: float, progress: float) -> float | None:
        if quality >= 0.8:
            share = self.rng.uniform(0.35, 0.45) if progress < 0.7 else self.rng.uniform(0.60, 0.68)
        elif quality >= 0.35:
            share = self.rng.uniform(0.012, 0.065)
        else:
            return None
        return obs.balance * share


class Beta(Andreea):
    """beta (game 20), the Andreea ladder of the Andrei author: 47-48% of cash on the best two-zone
    stores (rounds 1 and 22, lost), no bid on a one-zone store before three quarters of the auction,
    then 9-26% on them (26,034 won in round 32); with a store, the Andrei second-store caps (64,874 =
    88% of the rest on a 0.85 store, lost; 23,878 won on a 0.65 store)."""

    name = "real_beta"
    description = "Real field, beta (game 20): +50 ladder to 45-48% of cash on top stores, one-zone stores only from round 31 (9-26%)"

    def _first_cap(self, obs: Observation, quality: float, progress: float) -> float | None:
        if quality >= 0.8:
            return obs.balance * self.rng.uniform(0.45, 0.48)
        if progress >= 0.75 and quality >= 0.4:
            return obs.balance * self.rng.uniform(0.09, 0.26)
        return None


class Octabot7(_Octabot):
    name = "real_octabot7"
    description = "Real field, Octabot (game 7): the two late steps up to 90% of cash; 10-tick contracts while short of cash; price 28, then 34 to 40"
    cash_cap = 0.9
    start_duration = 10

    def _level(self, obs: Observation, store_id: int) -> float:
        elapsed = self._elapsed(obs)
        return 28.0 if elapsed < 0.2 else 34.5 if elapsed < 0.7 else 36.0 if elapsed < 0.8 else 38.0 if elapsed < 0.9 else 40.0


class Moto1(_RealTeam):
    """Moto1 (game 7): one bid at 7.4 s (about 20% of cash times the store's quality, or 800 over
    the visible bid), +800 over a late bid at 9.77 s, up to about 51% of cash; 10- then 15-tick
    contracts at +1, never cancelled; price 37 rising to 40."""

    name = "real_moto1"
    description = "Real field, Moto1 (game 7): 800 over the visible bid at 7.4 s and at 9.8 s, up to 51% of cash; 10-15-tick contracts at +1; price 37-40"
    premium = 1
    roll = False
    start_duration = 10
    max_duration = 15

    def _wake(self, index: int, late: int) -> bool:
        return late in (10, LATE, FINAL)

    def _bid(self, obs: Observation, rnd: RoundInfo, plan: dict[str, Any], index: int, late: int,
             news: bool) -> float | None:
        cash, k = obs.balance, self._cash_scale(obs)
        cap = 0.51 * cash
        if self._at(late, self._window(obs, 10)) and plan["bids"] == 0:
            # 19,104 on a two-zone store in round 6, 7,528 on a one-zone store in round 32; it won only in
            # rounds 35 (38,281) and 39 (21,800 = +800 over a late bid).
            quality, late_game = self._quality(obs, rnd), self._progress(obs) >= 0.75
            if quality < 0.4 or (len(rnd.zone_names) < 2 and not late_game):
                return None
            base = (0.65 if late_game else 0.2) * cash * quality
            amount = max(rnd.high_bid + 800 * k, base)
            return amount if amount <= cap else None
        if late == LATE and plan["bids"] > 0 and news:
            amount = rnd.high_bid + 800 * k
            return amount if amount <= cap else None
        return None

    def _level(self, obs: Observation, store_id: int) -> float:
        return 37.0 + min(3, math.floor(self._elapsed(obs) * 4))


class _Answerer7(_Answerer):
    """The five of one author as they played game 7: they answer every bid of a round (Andreea's
    ladder) by x1.1-1.4 up to caps of a few thousand on one-zone stores; they sell at 40-42 from the
    first tick and their ratings sink."""

    raise_by = (1.1, 1.4)
    opens = 0.4
    top_cap = 0.1                # stores won for 3,673-8,565 on one-zone stores of 0.4-0.5 of the best
    power = 1.0
    second_cap = 0.06            # second stores for 3.8-5.9% of what was left
    most_room = True             # 2-12% of their units from the 18-credit suppliers (Q Jumper excepted)
    roll = True
    price = 41.0

    def _level(self, obs: Observation, store_id: int) -> float:
        return self.price


class RivalLeader7(_Answerer7):
    name = "real_rival_leader7"
    description = "Real field, Rival Leader (game 7): answers bids up to 60% of cash on a two-zone store; price 35, then 41"
    top_cap = 0.6
    power = 3.0                  # 58,492 on a two-zone store, 7,367 on a one-zone one
    second_cap = 0.18
    premium = 1

    def _level(self, obs: Observation, store_id: int) -> float:
        return 35.0 if self._elapsed(obs) < 0.4 else 41.0


class Echipa13_7(_Answerer7):
    name = "real_echipa13_7"
    description = "Real field, Echipa 13 (game 7): answers bids up to 30-40% of cash even on one-zone stores; price 41"
    top_cap = 0.6                # 32,450 and 41,566 on stores of 118 and 149 customers
    power = 1.0
    second_cap = 0.62


class QJumper7(_Answerer7):
    name = "real_q_jumper7"
    description = "Real field, Q Jumper (game 7): answers bids up to a few thousand on small stores; +3 offers; price 41"
    premium = 3
    most_room = False            # 100% of its units from the cheapest suppliers, at +3


class Sniper7(_Answerer7):
    name = "real_sniper7"
    description = "Real field, Sniper (game 7): answers bids up to a few thousand on small stores; price 41"


class Echipa14_7(_Answerer7):
    name = "real_echipa14_7"
    description = "Real field, Echipa 14 (game 7): answers bids up to a few thousand on small stores; price 41"


class AlphaZ(Andrei):
    """alpha-Z (game 20): the Andrei shop, but one sealed bid at 8.0 s instead of the ladder: 79-81%
    of cash on a two-zone store in about 40% of their rounds (81,342 lost, 78,657 won), then about
    4% of the rest for a second store (785)."""

    name = "real_alphaz"
    description = "Real field, alpha-Z (game 20): one bid of 79-81% of cash at 8.0 s on two-zone stores, 4% for a second; the Andrei shop"

    def _wake(self, index: int, late: int) -> bool:
        return late == 7

    def _draw(self, obs: Observation, rnd: RoundInfo) -> dict[str, Any]:
        r = self.rng
        return {"keen": r.random() < 0.4, "share": r.uniform(0.79, 0.81)}

    def _bid(self, obs: Observation, rnd: RoundInfo, plan: dict[str, Any], index: int, late: int,
             news: bool) -> float | None:
        if not plan["keen"] or not self._at(late, self._window(obs, 7)):
            return None
        if self.owned(obs) == 0:
            return plan["share"] * obs.balance if self._quality(obs, rnd) >= GOOD_STORE else None
        return 0.04 * obs.balance


class Idle(_RealTeam):
    """The three Stefan teams of game 17: no accepted bid, no store, no action (a bot that did not
    run). Kept so that a line-up has the real number of seats; it ends DNQ."""

    name = "real_idle"
    description = "Real field, idle seat: never bids, never acts (the Stefans of game 17)"

    def _bid(self, obs: Observation, rnd: RoundInfo, plan: dict[str, Any], index: int, late: int,
             news: bool) -> float | None:
        return None

    def playing_actions(self, obs: Observation) -> Sequence[Action]:
        return []


OPPONENTS: tuple[type[BaseOpponent], ...] = (
    Andrei70, Andrei30, Andrei20, Andrei5,
    Diana1, Diana2, Diana3,
    Stefan1, Stefan2,
    Ioan1, Ioan2,
    Octabot3, Octabot4,
    RivalLeader, QJumper, Echipa13, Sniper, Echipa14,
    Andrei, Diana13, Diana17, Stefan13, FixedBidder, Bot3, Bot4, Bot5, Bot6, Bot7, Bot8,
    Erikobot, Scavenger, Echipa13g, Echipa14g, Idle, Sumac, Kappa, Beta, Stefan2g20, Wildcard2g20, Echipa13g20,
    Sniper17, Wildcard1, Wildcard2,
    AlphaZ, Andrei7, Andreea, Ioan1g7, Octabot7, Moto1, RivalLeader7, Echipa13_7, QJumper7, Sniper7, Echipa14_7,
)

#: Who is who: for each practice match the real teams in the order of the final ranking, each with
#: the clone that plays it (``None`` = one of our own bots, played by SpiceBot in the line-ups).
REAL_TEAMS: dict[str, tuple[tuple[str, str | None], ...]] = {
    "game12": (
        ("Diana 2", "real_diana2"), ("Andrei 70%", "real_andrei70"), ("Ioan 1", "real_ioan1"),
        ("Andrei 30%", "real_andrei30"), ("Andrei 5%", "real_andrei5"), ("Stefan 1", "real_stefan1"),
        ("Byte M3 Pro", None), ("Andrei 20%", "real_andrei20"), ("Octabot 4", "real_octabot4"),
        ("Octabot 3", "real_octabot3"), ("Stefan 2", "real_stefan2"), ("Diana 3", "real_diana3"),
        ("Diana 1", "real_diana1"), ("Ioan 2", "real_ioan2"), ("Byte M3 Pro 2", None),
        ("Q Jumper", "real_q_jumper"), ("Echipa 13", "real_echipa13"), ("Rival Leader", "real_rival_leader"),
        ("Sniper", "real_sniper"), ("Echipa 14", "real_echipa14"),
    ),
    "game13": (
        ("Diana 1", "real_diana13"), ("Diana 2", "real_diana13"), ("Andrei", "real_andrei"),
        ("Diana 3", "real_diana13"), ("Stefan 1", "real_stefan13"), ("Bot 2", "real_fixed35"),
        ("Stefan 2", "real_stefan13"), ("Erikobot-2", "real_erikobot"), ("Bot 1", "real_scavenger"),
        ("Echipa 14", "real_echipa14_late"), ("Byte M3 Pro", None), ("Bot 5", "real_bot5"),
        ("Byte M3 Pro 2", None), ("Bot 4", "real_bot4"), ("Bot 8", "real_bot8"),
        ("Erikobot-1", "real_erikobot"), ("Echipa 13", "real_echipa13_late"), ("Bot 3", "real_bot3"),
        ("Bot 6", "real_bot6"), ("Bot 7", "real_bot7"),
    ),
    # The Greek letters are the team names of game 17 (alpha, omega, lambda, pi, gamma), written as escapes.
    "game17": (
        ("Diana 2", "real_diana17"), ("\u03b1", "real_andrei"), ("Diana 1", "real_diana17"),
        ("Echipa 13", "real_echipa13_late"), ("\u03c9", "real_bot4"), ("Diana 3", "real_diana17"),
        ("Erikobot-2", "real_erikobot"), ("Sniper", "real_sniper_late"), ("\u03bb", "real_scavenger"),
        ("Wildcard2", "real_wildcard2"), ("Wildcard1", "real_wildcard1"), ("Echipa 14", "real_echipa14_late"),
        ("\u03c0", "real_bot3"), ("Byte M3 Pro", None), ("\u03b3", "real_fixed35"), ("Erikobot-1", "real_erikobot"),
        ("Stefan 1", "real_idle"), ("Stefan 2", "real_idle"), ("Stefan 3", "real_idle"),
    ),
    # Game 20 (practice20, no bot of ours): alpha-Z, beta, pi, lambda, gamma, phi, kappa as escapes.
    "game20": (
        ("Diana 3", "real_diana17"), ("\u03b1Z", "real_alphaz"), ("Diana 1", "real_diana17"),
        ("Stefan 1", "real_stefan1"), ("\u03b2", "real_beta"), ("\u03c0", "real_bot3"),
        ("Erikobot-1", "real_erikobot"), ("Sniper", "real_sniper_late"), ("Erikobot-2", "real_erikobot"),
        ("Stefan 3", "real_stefan13"), ("\u03bb", "real_scavenger"), ("Echipa 14", "real_echipa14_late"),
        ("Wildcard2", "real_wildcard2_20"), ("Stefan 2", "real_stefan2_20"), ("Diana 2", "real_diana17"),
        ("\u03b3", "real_fixed35"), ("\u03c6", "real_bot5"), ("\u03ba", "real_kappa"),
        ("Echipa 13", "real_echipa13_20"),
    ),
    "game7": (
        ("Nutmeg House", "real_andrei7"), ("Clove House", "real_andrei7"), ("Ioan 1", "real_ioan1_7"),
        ("Stefan 1", "real_stefan1"), ("Byte M3 Pro", None), ("Sumac House", "real_sumac"),
        ("Andreea (Andrei era ocupat)", "real_andreea"), ("Fennel House", "real_fixed35"), ("Ioan 2", "real_ioan2"),
        ("Anise House", "real_andrei5"), ("Octabot", "real_octabot7"), ("Rival Leader", "real_rival_leader7"),
        ("Moto1", "real_moto1"), ("Cardamom House", "real_scavenger"), ("Mace House", "real_bot3"),
        ("Sniper", "real_sniper7"), ("Echipa 13", "real_echipa13_7"), ("Q Jumper", "real_q_jumper7"),
        ("Echipa 14", "real_echipa14_7"), ("Stefan 2", "real_stefan2"),
    ),
}
