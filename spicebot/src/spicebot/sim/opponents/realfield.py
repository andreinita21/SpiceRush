"""Real field: clones of the teams met on the teams' practice server (games 7 and 12 on the
Sunday40 map, 5-6 December 2026; exports in ``battles/``, forensics in ``docs/apex/realfield.md``).

Every other opponent in this package was written by us. These were written from what real teams
did: the auction rules come from the accepted-bid log of game 12 (who bid, when in the round and
how much), the shop rules from the per-team tables of the match export (price paths, supplier
shares, contract lengths, when a team stopped playing). Where the data does not settle a rule the
plainest one consistent with it is used and listed as an assumption in the report. They are tuned
to the data, not to win or lose against SpiceBot.

Kinds (the team names are those of game 12):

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

from spicebot.core.model import (Action, CancelContract, ContractInfo, Observation, RoundInfo, SubmitContract,
                                  SupplierInfo)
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
#: Live contracts kept free under the server's limit (cancels and renewals of one tick).
CONTRACT_MARGIN = 8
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
    max_duration: int | None = None  # longest contract it signs (None = the server's limit)
    start_duration = 5           # shortest contract it signs while cash is short
    buffer = 1.05                # deliveries ordered per unit of expected sales
    blind_orders = False         # order without looking at the shelf (the overflow is thrown away)
    max_cash_share = 0.9         # share of cash one tick's new contracts may commit
    patience = 2                 # ticks an order may wait in a supplier queue before it is given up
    max_over_cheapest: int | None = None  # buys only where the list price is at most the cheapest + this
    pieces = 1                   # contracts an order is cut into (small ones fit leftover capacity)
    stop_at: float | None = None  # share of the game after which the team does nothing at all

    def __init__(self, rng: random.Random) -> None:
        super().__init__(rng)
        self._slice: int | None = None
        self._plans: dict[int, dict[str, Any]] = {}
        self._best: float | None = None
        self._maxed_since: dict[int, int] = {}
        self._slots = 0  # contracts this tick may still add under the live-contract limit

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
        return sup.price + (self.premium if self.premium > 0 and used >= self.premium_from else 0)

    def _usable(self, obs: Observation) -> list[SupplierInfo]:
        """The suppliers this kind buys from, cheapest first (some kinds never go past the cheapest
        price levels, whatever is free there)."""
        ranked = self.by_price(obs)
        if self.max_over_cheapest is None or not ranked:
            return ranked
        floor = ranked[0].price
        return [s for s in ranked if s.price <= floor + self.max_over_cheapest]

    def _duration(self, obs: Observation, qty: int, budget: int) -> int | None:
        """The longest contract the whole need can be paid for, never shorter than
        ``start_duration``: short of cash a team signs short contracts for all it needs (and buys
        fewer units only when even the shortest one is too dear)."""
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
        for sup in self._usable(obs):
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
        claimed, waiting = self._queue_state(obs, gone)
        may_order = self._allow_new_orders(obs)
        self._slots = LIVE_CONTRACT_LIMIT - CONTRACT_MARGIN - len(obs.contracts)
        wants: list[tuple[int, int, list[ContractInfo]]] = []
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
            duration = self._duration(obs, need, budget)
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

    def _wake(self, index: int, late: int) -> bool:
        return index <= 2  # it opens as soon as its cooldown from the previous round allows

    def _draw(self, obs: Observation, rnd: RoundInfo) -> dict[str, Any]:
        quality = self._quality(obs, rnd)
        progress = self._progress(obs)
        cap = None
        if self.owned(obs) == 0:
            wanted = quality >= GOOD_STORE or (progress >= 0.4 and quality >= FAIR_STORE)
            if wanted and self.rng.random() < self.join:
                left = max(1, self._rounds_left(obs)) / max(1, len(obs.stores))
                share = 0.4457 * quality ** 1.93 / left ** 0.885 * self.appetite
                cap = obs.balance * min(0.85, share * math.exp(self.rng.gauss(0.0, self.noise)))
        elif quality >= self.second_quality and self.rng.random() < self.second_join:
            share = self.second_base + 2.2 * (progress - 0.4)
            cap = obs.balance * max(0.15, min(self.second_max, share))
        return {"cap": cap, "open": self.rng.random() < self.open_first, "answers": 0}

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
        if late <= EARLY_LATE:
            # In the last 750 ms it answers a bid by one opening bid, and only where it had bid.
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
    """One sealed bid in the last slice: population of the store's zones times a rate."""

    premium = 1
    base = 29.0
    second_from = 0.3            # share of the rounds closed before it bids for a second store

    def __init__(self, rng: random.Random) -> None:
        super().__init__(rng)
        #: Share of cash bid per unit of (population of the store's zones / population of the map):
        #: 67-89 credits per inhabitant in the four first-store bids seen (4.5-6.0 on Sunday40).
        self._rate = rng.uniform(4.49, 5.96)

    def _bid(self, obs: Observation, rnd: RoundInfo, plan: dict[str, Any], index: int, late: int,
             news: bool) -> float | None:
        if late != FINAL:
            return None
        cash = obs.balance
        if self.owned(obs) > 0:
            return cash * self.rng.uniform(0.773, 0.784) if self._progress(obs) >= self.second_from else None
        total = sum(z.population for z in obs.zones.values())
        here = self.round_population(obs, rnd)
        if total <= 0 or here < 1.2 * total / max(1, len(obs.zones)):
            return None
        return min(0.955 * cash, self._rate * here / total * cash)


class Stefan1(_Stefan):
    name = "real_stefan1"
    description = "Real field, Stefan 1: one sealed bid 110 ms before the end, by the zones' population; 78% of the rest for a second store"


class Stefan2(_Stefan):
    name = "real_stefan2"
    description = "Real field, Stefan 2: the same sealed bidder with its own rate per inhabitant"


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


OPPONENTS: tuple[type[BaseOpponent], ...] = (
    Andrei70, Andrei30, Andrei20, Andrei5,
    Diana1, Diana2, Diana3,
    Stefan1, Stefan2,
    Ioan1, Ioan2,
    Octabot3, Octabot4,
    RivalLeader, QJumper, Echipa13, Sniper, Echipa14,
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
}
