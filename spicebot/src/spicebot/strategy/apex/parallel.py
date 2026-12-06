"""apex_predator, module ``parallel``: the auction with several rounds open together.

The server sells the stores zone by zone (``ZONE_PARALLEL``): the stores whose lowest zone is the
same open together as one *lot*, the lots open in the order of the zone ids, and a lot of one
store is merged into the next. Three facts of that mechanism carry this module
(docs/apex/parallel.md has the mathematics and the measurements):

* **The schedule is known.** Every lot still to come can be listed from the published map, so a
  bid can be weighed against what the later lots are expected to offer.
* **A zone is final once its lot has closed.** Every store of a zone is sold in the lot of that
  zone or in an earlier one, so when a lot opens the owners already in its zone are known for
  good and the only newcomers are the stores open right now.
* **One bid per lot is sealed.** A bid placed in the last moments is seen by nobody before the
  rounds close, and the cooldown leaves room for exactly one.

What rivals pay is not assumed but read from the rounds that have closed: for a store about as
attractive as this one, how often nobody bid and what the highest rival bid was, as a multiple
of what rivals could be expected to pay (their cash spread over the stores they can still buy).

With every ``parallel_`` switch off, or with one round open at a time, on a map whose zones are
not published, while a first store is at risk, or when anything expected is missing, the decision
is the one of ``enhanced_v3``.
"""

from __future__ import annotations

import math
import zlib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from spicebot.core.model import Observation, RoundInfo
from spicebot.rules.formulas import max_contract_duration
from spicebot.strategy.baseline import BaselineAgent
from spicebot.strategy.forecast import peak_profit_per_customer

if TYPE_CHECKING:
    from spicebot.strategy.apex_predator import ApexPredatorConfig

#: Prices rivals are assumed to pay for a store they want before any round has closed, as
#: multiples of ``parallel_prior_price``: five equally likely levels around it. They only shape
#: the first decisions; every closed round counts as much as ``1 / parallel_prior_weight`` of them.
_PRIOR_SPREAD = (0.6, 0.8, 1.0, 1.2, 1.4)
#: The plan's cheapest bid stands for the small sums: half a cash step.
_SMALL_BID_STEPS = 0.5
#: A win chance has to rise by more than this for a dearer bid to be worth a line in the plan.
_GAIN = 1e-9
#: Rival prices are laid on a grid of this many steps up to _CURVE_SPAN times the expected price
#: of a store (nobody has been seen paying more than that): the resolution of a sum, not a tunable.
_CURVE_STEPS = 40
_CURVE_SPAN = 2.0
#: Stores whose standing agrees to this many decimals share one curve in the plan.
_STANDING_DIGITS = 2
#: Largest value of a CRC-32, which spreads team names evenly over 0..1.
_CRC_SPAN = 0xFFFFFFFF
#: The premium of a credit of working capital falls with the square of the share of the need still
#: missing (gone once the need is covered); its integral has this power. Same shape as the module
#: ``auction`` uses, so that both auctions value cash alike.
_CAPITAL_POWER = 3


@dataclass(slots=True)
class _Seen:
    """One store while its lot is open: what its closing price will be compared with."""

    lot: int
    relative: float  # its standing: appeal against the best store left, times against the best of its lot
    unit: float  # what rivals could be expected to pay for it: their cash spread by appeal
    visible: int = 0  # highest bid in view the last time we looked
    ours: bool = False  # ... and whether it was ours
    sealed: int = 0  # our own bid placed at the final call (0 = none)


@dataclass(frozen=True, slots=True)
class Sale:
    """What one closed round showed about rivals. Prices are multiples of the store's ``unit``,
    so rounds of different stores, maps and budgets can be compared."""

    lot: int
    relative: float
    #: The bid in view at our last look (0 = nobody had bid), and whether it was ours.
    visible: float
    ours: bool
    #: The highest rival bid placed after that look (0 = none: the bid in view stood).
    sealed: float

    @property
    def rival(self) -> float | None:
        """The most a rival bid for the store; ``None`` if our own bid kept rivals from showing it."""
        if self.ours:
            return self.sealed if self.sealed > 0 else None
        return max(self.visible, self.sealed)


@dataclass(slots=True)
class _Outlook:
    """What does not change while a lot is open: computed once when it opens."""

    key: tuple[Any, ...]
    lot: int
    free: int  # our free slots
    value: float  # credits one customer earns over the game
    step: float  # the plan counts cash in steps of this many credits
    relative: dict[int, float] = field(default_factory=dict)  # every store not yet closed
    unit: dict[int, float] = field(default_factory=dict)
    chance: dict[int, float] = field(default_factory=dict)  # later stores: chance of a rival owner
    #: later[f][i]: what the rest of the auction is worth after this lot with f free slots and
    #: i steps of cash (customers in credits, plus the cash kept).
    later: list[list[float]] = field(default_factory=list)


class ParallelMixin:
    """Bids while several rounds are open; everything else goes to the next class in line."""

    cfg: ApexPredatorConfig

    def __init__(self, cfg: ApexPredatorConfig) -> None:
        super().__init__(cfg)  # type: ignore[call-arg]
        self._par_closed = 0
        self._par_opening: frozenset[tuple[int, int | None]] | None = None
        #: What the auction has taught about rivals: the part worth carrying to the next game of
        #: the same field (a later stage may keep it; today it is cleared with the rest).
        self.parallel_sales: list[Sale] = []
        #: Set to a list to have every sealed decision explained into it (experiments only).
        self.parallel_trace: list[dict[str, Any]] | None = None
        self._par_reset()

    def _par_reset(self) -> None:
        self.parallel_sales = []
        self._par_lots: list[tuple[int, ...]] = []
        self._par_lot_of: dict[int, int] = {}
        self._par_seen: dict[int, _Seen] = {}
        self._par_outlook: _Outlook | None = None
        self._par_choice: tuple[tuple[Any, ...], int | None, int] | None = None

    # ------------------------------------------------------------------ the decision

    def _choose_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        # A new auction starts from nothing: the count of closed rounds fell, or (after an auction
        # that closed nothing while we looked) the first lot is not the one this state was built for.
        opening = frozenset((r.round_id, r.store_id) for r in obs.open_rounds) if obs.rounds_closed == 0 else None
        if obs.rounds_closed < self._par_closed or (opening is not None and opening != self._par_opening):
            self._par_reset()
        if opening is not None:
            self._par_opening = opening
        self._par_closed = obs.rounds_closed
        outlook = self._par_look(obs, rnd) if self.cfg.parallel_plan else None
        if outlook is None:
            return super()._choose_bid(obs, rnd, final=final)  # type: ignore[misc]
        self._watch(obs, final=final)  # type: ignore[attr-defined]  # the base keeps learning too
        self._par_note(obs)
        if not final:
            return None
        key = (obs.rounds_closed, frozenset(r.round_id for r in obs.open_rounds))
        if self._par_choice is None or self._par_choice[0] != key:
            self._par_choice = (key, *self._par_sealed(obs, outlook))
        _, round_id, amount = self._par_choice
        if round_id != rnd.round_id or amount <= rnd.high_bid:
            return None
        seen = self._par_seen.get(rnd.store_id) if rnd.store_id is not None else None
        if seen is not None:
            seen.sealed = amount
        return amount

    def _par_look(self, obs: Observation, rnd: RoundInfo) -> _Outlook | None:
        """The outlook of the lot now open, or ``None`` when the decision is not ours to take."""
        rules = obs.auction
        if rules is None or len(obs.open_rounds) <= 1:
            return None
        if rnd.store_id is None or rnd.store_id not in obs.stores or not self._map_known(obs):  # type: ignore[attr-defined]
            return None
        if not self._par_spare(obs, rules):
            return None
        owned = len(obs.my_store_ids)
        if owned == 0 and self._first_store_at_risk(obs):  # type: ignore[attr-defined]
            return None  # the protections of the adaptive strategy decide
        free = rules.max_stores_per_team - owned
        if free <= 0:
            return None
        lot = self._par_lot(obs)
        if lot is None:
            return None
        self._par_learn(obs)
        key = (obs.rounds_closed, lot, obs.balance, owned)
        if self._par_outlook is None or self._par_outlook.key != key:
            self._par_outlook = self._par_build(obs, key, lot, free)
        return self._par_outlook

    def _par_spare(self, obs: Observation, rules: Any) -> bool:
        """Whether the map has stores to spare: at least ``parallel_spare_stores`` stores per slot
        of all teams. Where every store is sold (40 stores for 20 teams of 2, the Default map) the
        first store is always bought by the protections and the plan only chose the second one,
        worse than `enhanced_v3` in whole games (docs/apex/parallel.md, W1): the module stands aside."""
        slots = max(1, obs.team_count * rules.max_stores_per_team)
        return len(obs.stores) >= self.cfg.parallel_spare_stores * slots

    # ------------------------------------------------------------------ the schedule

    def _par_lot(self, obs: Observation) -> int | None:
        """Index of the lot now open, or ``None`` if the rounds in view do not fit the schedule
        the map implies (then nothing here applies)."""
        if not self._par_lot_of:
            self._par_lots = _lots(obs)
            self._par_lot_of = {sid: i for i, lot in enumerate(self._par_lots) for sid in lot}
        lots = {self._par_lot_of.get(r.store_id, -1) for r in obs.open_rounds if r.store_id is not None}
        if len(lots) != 1:
            return None
        (lot,) = lots
        if lot < 0:
            return None
        for sid, index in self._par_lot_of.items():
            closed = sid in obs.auctioned_store_ids
            if (index < lot and not closed) or (index > lot and closed):
                return None
        return lot

    # ------------------------------------------------------------------ what rivals have shown

    def _par_note(self, obs: Observation) -> None:
        """Remember the bids in view: the last look before a round closes is what its closing
        price is compared with."""
        for r in obs.open_rounds:
            seen = self._par_seen.get(r.store_id) if r.store_id is not None else None
            if seen is not None:
                seen.visible = r.high_bid if r.leader is not None else 0
                seen.ours = r.leader == obs.me

    def _par_learn(self, obs: Observation) -> None:
        for sid in [s for s in self._par_seen if s in obs.auctioned_store_ids]:
            seen = self._par_seen.pop(sid)
            price = obs.closing_prices.get(sid)
            store = obs.stores.get(sid)
            if price is None or store is None or seen.unit <= 0:
                continue
            stood = seen.ours and price <= seen.visible  # our bid in view was never topped
            if not stood and (store.owner == obs.me or (seen.sealed > 0 and price == seen.sealed)):
                continue  # our sealed bid was the highest: what rivals bid under it was never shown
            sealed = price if price > seen.visible else 0
            self.parallel_sales.append(
                Sale(seen.lot, seen.relative, seen.visible / seen.unit, seen.ours, sealed / seen.unit)
            )

    def _par_curve(self, standing: float, led: bool | None, visible: float = 0.0) -> list[float]:
        """Chance that the most rivals bid for a store of this standing stays below a price, on
        the grid of :func:`_curve` (prices in units of the store; entry 0: no rival bids at all).

        ``led`` chooses the question. ``None``: the most rivals will have bid when the round
        closes, for a store of a later lot. ``False``: the same for a store nobody is seriously
        bidding on at the final call. ``True``: the highest bid still to come on a store that has
        a serious bid in view (``visible``, in units).

        The answer is read from the closed rounds of stores of about the same standing, each price
        spread over ``parallel_spread`` around what was paid, on top of a prior that weighs as
        much as ``parallel_prior_weight`` rounds."""
        cfg = self.cfg
        pairs: list[tuple[float, float]] = []
        for sale in self.parallel_sales[-cfg.parallel_memory :]:
            weight = 1.0 - abs(sale.relative - standing) / cfg.parallel_band
            if weight <= 0:
                continue
            serious = sale.visible >= cfg.parallel_serious
            if led:
                if serious:
                    pairs.append((sale.sealed, weight))
                continue
            price = sale.rival
            if price is None or (led is False and serious):
                continue  # a store somebody bid on early says nothing about one nobody bids on
            pairs.append((price, weight))
        prior = cfg.parallel_prior_weight
        each = 1.0 / len(_PRIOR_SPREAD)
        if led:
            hold = cfg.parallel_prior_hold
            pairs.append((0.0, prior * hold))
            for level in _PRIOR_SPREAD:
                price = max(cfg.parallel_prior_price * level, visible * (1.0 + cfg.parallel_spread))
                pairs.append((price, prior * (1.0 - hold) * each))
        else:
            wanted = 1.0 / (1.0 + math.exp(-(standing - cfg.parallel_prior_mid) / cfg.parallel_prior_width))
            pairs.append((0.0, prior * (1.0 - wanted)))
            for level in _PRIOR_SPREAD:
                pairs.append((cfg.parallel_prior_price * level, prior * wanted * each))
        return _curve(pairs, cfg.parallel_spread)

    # ------------------------------------------------------------------ what a store brings

    def _par_customers(self, obs: Observation, mine: set[int], chance: Mapping[int, float]) -> float:
        """Customers of ``mine`` when every other unsold store has the given chance of a rival
        owner: the exact expectation over which of them find one."""
        total = 0.0
        zones = {z for sid in mine for z in (obs.stores[sid].zone_ids or ()) if z in obs.zones}
        for zid in zones:
            zone = obs.zones[zid]
            ours, certain = 0, 0
            spread = [1.0]  # spread[n]: chance of n further rival owners
            for sid in zone.store_ids:
                if sid in mine:
                    ours += 1
                    continue
                store = obs.stores.get(sid)
                if store is None:
                    continue
                if store.owner is not None:
                    certain += 1
                    continue
                p = chance.get(sid, 0.0)
                if p >= 1.0:
                    certain += 1
                elif p > 0.0:
                    wider = [0.0] * (len(spread) + 1)
                    for n, q in enumerate(spread):
                        wider[n] += q * (1.0 - p)
                        wider[n + 1] += q * p
                    spread = wider
            share = 0.0
            for n, q in enumerate(spread):
                others = certain + n
                share += q * ours / (ours + others) * (self.cfg.contested_worth if others else 1.0)
            total += zone.population * share
        return total

    def _par_customer_value(self, obs: Observation) -> float | None:
        """Credits one customer earns over the game, as the base strategy values a store."""
        if obs.wholesale_mean <= 0:
            return None
        ticks = obs.playing_ticks if obs.playing_ticks is not None else self.cfg.parallel_ticks
        longest = max_contract_duration(ticks, obs.params.max_contract_duration_fraction)
        cost = obs.wholesale_mean * BaselineAgent._overhead(self, obs, longest)  # type: ignore[arg-type]
        return peak_profit_per_customer(obs.params, obs.wholesale_mean, cost) * ticks

    def _par_capital_need(self, obs: Observation) -> float:
        """Working capital one store needs after the auction: ``parallel_capital_ticks`` ticks of
        full stock for a fair share of the customers (everybody, over the stores that will be
        sold: every store of the map or every slot of every team, whichever is fewer)."""
        rules = obs.auction
        assert rules is not None
        people = sum(z.population for z in obs.zones.values())
        sold = max(1, min(len(obs.stores), obs.team_count * rules.max_stores_per_team))
        units = self.cfg.parallel_capital_ticks * people / sold * obs.params.demand_per_customer
        return max(0.0, units * obs.wholesale_mean)

    def _par_cash_worth(self, cash: float, need: float) -> float:
        """What ``cash`` left after the auction is worth: ``parallel_cash_value`` per credit, plus,
        while it does not cover the working capital ``need``, up to ``parallel_capital_worth``
        more per credit (the premium falls with the square of the share still missing). Our shop
        grows slowly from little cash and a game dies when it runs out (docs/apex/parallel.md);
        with ``parallel_capital_worth`` = 0 a credit is worth the same at any balance."""
        cfg = self.cfg
        worth = cfg.parallel_cash_value * cash
        if need <= 0 or cfg.parallel_capital_worth <= 0:
            return worth
        missing = max(0.0, 1.0 - cash / need)
        return worth + cfg.parallel_capital_worth * need / _CAPITAL_POWER * (1.0 - missing**_CAPITAL_POWER)

    # ------------------------------------------------------------------ the outlook of a lot

    def _par_build(self, obs: Observation, key: tuple[Any, ...], lot: int, free: int) -> _Outlook | None:
        rules = obs.auction
        assert rules is not None
        cfg = self.cfg
        value = self._par_customer_value(obs)
        if value is None or value <= 0 or obs.balance <= 0:
            return None
        # How attractive every store not yet closed looks with the owners known today.
        owners = {
            z.id: sum(1 for sid in z.store_ids if sid in obs.stores and obs.stores[sid].owner is not None)
            for z in obs.zones.values()
        }
        appeal: dict[int, float] = {}
        for sid, index in self._par_lot_of.items():
            if index < lot or sid not in obs.stores:
                continue
            appeal[sid] = sum(
                obs.zones[z].population / (1 + owners[z])
                for z in obs.stores[sid].zone_ids or ()
                if z in obs.zones
            )
        best = max(appeal.values(), default=0.0)
        if best <= 0:
            return None
        # Rivals place one sealed bid per lot too, and mostly on its best store: a store stands
        # as high as its appeal against the best store left and against the best of its own lot.
        lot_best: dict[int, float] = {}
        for sid, a in appeal.items():
            index = self._par_lot_of[sid]
            lot_best[index] = max(lot_best.get(index, 0.0), a)
        # What rivals can be expected to pay: their cash, spread by appeal over the stores they
        # still have room for.
        cash, slots = self._par_rival_means(obs)
        wanted = sum(sorted(appeal.values(), reverse=True)[: max(1, slots)])
        level = cash / wanted if wanted > 0 else 0.0
        outlook = _Outlook(key, lot, free, value, obs.balance / cfg.parallel_grid)
        for sid, a in appeal.items():
            top = lot_best[self._par_lot_of[sid]]
            outlook.relative[sid] = (a / best) * (a / top if top > 0 else 0.0)
            outlook.unit[sid] = level * a
            if self._par_lot_of[sid] == lot and sid not in self._par_seen:
                self._par_seen[sid] = _Seen(lot, outlook.relative[sid], level * a)
        # Later stores: how likely a rival ends up owning each, and what each would bring us.
        later = [sid for sid in appeal if self._par_lot_of[sid] > lot]
        curves: dict[float, list[float]] = {}
        curve_of: dict[int, list[float]] = {}
        for sid in later:
            standing = round(outlook.relative[sid], _STANDING_DIGITS)
            if standing not in curves:
                curves[standing] = self._par_curve(standing, None)
            curve_of[sid] = curves[standing]
            outlook.chance[sid] = 1.0 - curve_of[sid][0]
        mine = set(obs.my_store_ids)
        have = self._par_customers(obs, mine, outlook.chance)
        options: dict[int, list[tuple[float, list[tuple[int, float]]]]] = {}
        for sid in later:
            adds = self._par_customers(obs, mine | {sid}, outlook.chance) - have
            if adds <= 0:
                continue
            levels = self._par_levels(curve_of[sid], outlook.unit[sid], outlook.step)
            options.setdefault(self._par_lot_of[sid], []).append((adds * value, levels))
            if self.parallel_trace is not None:
                self.parallel_trace.append({"plan": lot, "store": sid, "adds": adds, "levels": levels,
                                            "step": outlook.step, "relative": outlook.relative[sid]})
        outlook.later = self._par_plan(obs, outlook, options)
        return outlook

    def _par_rival_means(self, obs: Observation) -> tuple[float, int]:
        """(cash, free slots) of the rivals that can still take a store. Cash is the starting
        balance less what each paid for its stores: known from the closing prices, and so not
        stale between lots the way the standings are."""
        rules = obs.auction
        assert rules is not None
        paid: dict[str, int] = {}
        owned: dict[str, int] = {}
        for sid, store in obs.stores.items():
            if store.owner is not None and store.owner != obs.me:
                owned[store.owner] = owned.get(store.owner, 0) + 1
                paid[store.owner] = paid.get(store.owner, 0) + obs.closing_prices.get(sid, 0)
        cash, slots = 0.0, 0
        for team, count in owned.items():
            if count < rules.max_stores_per_team:
                cash += max(0, rules.starting_balance - paid.get(team, 0))
                slots += rules.max_stores_per_team - count
        untouched = max(0, obs.team_count - 1 - len(owned))
        cash += untouched * rules.starting_balance
        slots += untouched * rules.max_stores_per_team
        return cash, slots

    def _par_levels(self, curve: Sequence[float], unit: float, step: float) -> list[tuple[int, float]]:
        """(cash steps, chance to win) for the bids worth planning with on a later store."""
        levels: list[tuple[int, float]] = []
        last = -1.0
        for j in range(self.cfg.parallel_grid + 1):
            chance = _read(curve, max(_SMALL_BID_STEPS, j) * step, unit)
            if chance > last + _GAIN:
                levels.append((j, chance))
                last = chance
            if chance >= 1.0:
                break
        return levels

    def _par_plan(
        self,
        obs: Observation,
        outlook: _Outlook,
        options: Mapping[int, list[tuple[float, list[tuple[int, float]]]]],
    ) -> list[list[float]]:
        """Worth of the lots after the one now open, by free slots and cash: at most one store
        per lot, each bid weighed against what the lots after it still offer."""
        rules = obs.auction
        assert rules is not None
        cfg = self.cfg
        grid = cfg.parallel_grid
        step = outlook.step
        owned = rules.max_stores_per_team - outlook.free
        seed = cfg.seed_share * rules.starting_balance
        floor = cfg.parallel_cash_floor * rules.starting_balance
        people = sum(z.population for z in obs.zones.values())
        storeless = cfg.parallel_storeless_cost * outlook.value * people / max(1, obs.team_count)
        need = self._par_capital_need(obs)

        def end(f: int) -> list[float]:
            stores = owned + outlook.free - f
            lost = storeless if stores == 0 else 0.0
            return [self._par_cash_worth(i * step, need * stores) - lost for i in range(grid + 1)]

        worth = [end(f) for f in range(outlook.free + 1)]
        for lot in range(len(self._par_lots) - 1, outlook.lot, -1):
            stores = options.get(lot)
            if not stores:
                continue
            before = [row[:] for row in worth]
            for f in range(1, outlook.free + 1):
                # Cash a bid may use: all but seed money for the stores owned after it, and never
                # below the floor of cash kept.
                kept = max(seed * (owned + outlook.free - f + 1), floor) / step
                for i in range(grid + 1):
                    stay = before[f][i]
                    best = stay
                    most = i - kept
                    for gain, levels in stores:
                        for j, chance in levels:
                            if j > most:
                                break
                            # The bid a plan picks is the one whose chance looks best, and so
                            # wins less often than it looks: only a share of it is believed.
                            got = stay + cfg.parallel_foresight * chance * (gain + before[f - 1][i - j] - stay)
                            if got > best:
                                best = got
                    worth[f][i] = best
        return worth

    # ------------------------------------------------------------------ the sealed bid

    def _par_sealed(self, obs: Observation, outlook: _Outlook) -> tuple[int | None, int]:
        """(round, amount) of the one bid placed where nobody can answer, or (None, 0)."""
        rules = obs.auction
        assert rules is not None
        cfg = self.cfg
        free = outlook.free
        # Who will own the other stores of this lot: a rival that leads one, or whoever bids in
        # the last moments as we do.
        chance = dict(outlook.chance)
        owned_by: dict[str, int] = {}
        for s in obs.stores.values():
            if s.owner is not None:
                owned_by[s.owner] = owned_by.get(s.owner, 0) + 1
        leads: dict[str, int] = {}
        for r in obs.open_rounds:
            if r.leader not in (None, obs.me):
                leads[r.leader] = leads.get(r.leader, 0) + 1
        comparable: dict[int, list[float]] = {}
        for r in obs.open_rounds:
            sid = r.store_id
            if sid is None or sid not in outlook.unit:
                continue
            unit = outlook.unit[sid]
            if r.leader == obs.me:
                chance[sid] = 0.0
                continue
            led = r.leader is not None and unit > 0 and r.high_bid >= cfg.parallel_serious * unit
            curve = self._par_curve(outlook.relative[sid], led, r.high_bid / unit if led else 0.0)
            comparable[sid] = curve
            unsold = curve[0]
            if r.leader is not None:
                room = max(0, rules.max_stores_per_team - owned_by.get(r.leader, 0))
                wins = min(1.0, room / leads[r.leader])
                chance[sid] = wins + (1.0 - wins) * (1.0 - unsold)
            else:
                chance[sid] = 1.0 - unsold
        mine = set(obs.my_store_ids)
        have = self._par_customers(obs, mine, chance)
        stay = _at(outlook.later[free], obs.balance / outlook.step)
        spendable = min(self._spendable(obs), obs.balance, rules.max_bid)  # type: ignore[attr-defined]
        spendable = min(spendable, obs.balance - math.ceil(cfg.parallel_cash_floor * rules.starting_balance))
        floor = max(rules.min_bid, math.floor(cfg.parallel_floor * rules.starting_balance))
        best: tuple[float, int | None, int] = (0.0, None, 0)
        trace: list[dict[str, Any]] = []
        picked: tuple[int, int, float, float] | None = None
        for r in obs.open_rounds:
            sid = r.store_id
            if sid is None or sid not in comparable:
                continue
            others = {k: v for k, v in chance.items() if k != sid}
            adds = self._par_customers(obs, mine | {sid}, others) - have
            if self.parallel_trace is not None:
                trace.append({"store": sid, "adds": adds, "unit": outlook.unit[sid], "high": r.high_bid,
                              "relative": outlook.relative[sid], "unsold": 1.0 - chance[sid], "bids": []})
            if adds <= 0:
                continue
            gain = adds * outlook.value
            limit = spendable
            if cfg.value_bid_share > 0:
                limit = min(limit, math.floor(cfg.value_bid_share * gain))
            limit = self._within_rival_cash(obs, int(limit))  # type: ignore[attr-defined]
            unit = outlook.unit[sid]
            curve = comparable[sid]
            lowest = max(floor, r.high_bid + 1)
            bids = {lowest, limit}
            bids.update(math.ceil(k * unit * _CURVE_SPAN / _CURVE_STEPS) for k in range(1, _CURVE_STEPS + 1))
            # Customers count for more than cash, but not for every team the same: a share fixed
            # by our name keeps teams that reason alike from all choosing the same store.
            keen = 1.0 - cfg.parallel_jitter * zlib.crc32(f"{obs.me}/{sid}".encode()) / _CRC_SPAN
            for bid in sorted(bids):
                if bid < lowest:
                    continue
                if bid > limit:
                    break
                wins = _read(curve, bid, unit)
                after = _at(outlook.later[free - 1], (obs.balance - bid) / outlook.step)
                edge = wins * (gain + after - stay) * keen
                if self.parallel_trace is not None:
                    trace[-1]["bids"].append((bid, round(wins, 3), round(gain + after - stay)))
                if edge > best[0]:
                    best = (edge, r.round_id, bid)
                    picked = (sid, bid, wins, gain)
        if self.parallel_trace is not None:
            self.parallel_trace.append({"lot": outlook.lot, "free": free, "balance": obs.balance, "stay": stay,
                                        "later": [row[:] for row in outlook.later], "stores": trace,
                                        "choice": (best[1], best[2]), "sales": len(self.parallel_sales),
                                        "picked": picked, "value": outlook.value})
        return best[1], best[2]


def _lots(obs: Observation) -> list[tuple[int, ...]]:
    """The lots of a zone-parallel auction in opening order (GameService.calculateBatches): each
    store goes to its lowest zone, and a lot of one store is merged into the next (the last one
    into the one before)."""
    assigned: set[int] = set()
    lots: list[list[int]] = []
    for zid in sorted(obs.zones):
        lot = [sid for sid in obs.zones[zid].store_ids if sid in obs.stores and sid not in assigned]
        assigned.update(lot)
        if lot:
            lots.append(lot)
    changed = True
    while changed and len(lots) > 1:
        changed = False
        for i, lot in enumerate(lots):
            if len(lot) == 1:
                target = i + 1 if i + 1 < len(lots) else i - 1
                lots[target].extend(lot)
                del lots[i]
                changed = True
                break
    return [tuple(lot) for lot in lots]


def _curve(pairs: Sequence[tuple[float, float]], spread: float) -> list[float]:
    """Chance that a price drawn from the weighted ``pairs`` is below k grid steps, for
    k = 0 .. _CURVE_STEPS (the grid spans _CURVE_SPAN units). A price of 0 is below everything
    (entry 0 is their share); a price p stands for anything from (1 - spread) p to (1 + spread) p."""
    curve = [0.0] * (_CURVE_STEPS + 1)
    total = sum(weight for _, weight in pairs)
    if total <= 0:
        return curve
    per_unit = _CURVE_STEPS / _CURVE_SPAN
    whole = [0.0] * (_CURVE_STEPS + 1)  # weight that is wholly below from step k on
    for price, weight in pairs:
        if price <= 0:
            whole[0] += weight
            continue
        low, high = (1.0 - spread) * price * per_unit, (1.0 + spread) * price * per_unit
        last = min(_CURVE_STEPS, math.ceil(high) - 1)
        for k in range(math.floor(low) + 1, last + 1):
            curve[k] += weight * (k - low) / (high - low)
        if last < _CURVE_STEPS:
            whole[last + 1] += weight
    below = 0.0
    for k in range(_CURVE_STEPS + 1):
        below += whole[k]
        curve[k] = (curve[k] + below) / total
    return curve


def _read(curve: Sequence[float], bid: float, unit: float) -> float:
    """Chance to win with ``bid`` on a store of the given unit, from its curve."""
    if unit <= 0:
        return 1.0  # no rival can pay anything
    return _at(curve, bid / unit * _CURVE_STEPS / _CURVE_SPAN)


def _at(row: Sequence[float], position: float) -> float:
    """``row`` read at a position between two of its entries."""
    position = max(0.0, min(float(len(row) - 1), position))
    low = math.floor(position)
    if low >= len(row) - 1:
        return row[-1]
    part = position - low
    return row[low] * (1.0 - part) + row[low + 1] * part
