"""apex_predator, module ``pricing``: the shelf price as an optimal-control problem.

The price of a store buys two things: this tick's profit, and a rating change that moves the
store's share of its zones' customers for the rest of the game. ``enhanced_v3`` values a rating
point at ``rating_weight`` times today's profit per customer times the customers a point attracts
times the ticks left, whatever the state of the game. The derivation in docs/apex/pricing.md shows
what that leaves out:

* a point is worth customers only until the store reaches the top rating; from there the price
  that just holds the rating is charged, and an earlier arrival is worth what one more tick at
  that price is worth, not the rest of the game;
* a lower price also lowers the zone's sales-weighted average, so every rival above it loses
  rating: half or more of the gain in share in a small zone;
* what a future customer is worth is the margin of the price we will charge then, not today's
  best one-tick margin;
* rivals answer a lower price with a lower price, which gives part of the gain back.

``pricing_plan`` replaces the valuation by the co-states of that problem. Each tick, per store, the
zones are projected to the end of the game on a coarse time grid (our rating under a planned price
path, every rival's rating from the drift it shows), the co-states are summed backwards (the value
of one more rating point of ours, the value of one less for each rival) and the planned path is
improved step by step: the forward-backward sweep of Pontryagin's principle, warm-started from the
previous tick. The price of the coming tick then maximises

    profit(p) + value of our point * rating change(p) + sum over rivals (their value * their change(p))

with the rating change of the server's own formula, as before. With ``pricing_plan`` off, or
whenever the model cannot be built (no rival, unknown zone, an error), the decision is the one of
``enhanced_v3`` (``super()``).

State of the module is reset when a new game starts with the same agent object (the tick goes
back), like the state of ``AdaptiveAgent``. What a later stage could carry from one round to the
next is kept apart in :class:`PricingKnowledge` (``self.pricing_knowledge``); nothing is carried yet.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from spicebot.api.contract import MAX_RETAIL_PRICE, PHASE_PLAYING
from spicebot.core.model import Observation
from spicebot.rules.formulas import (
    allocate_stock,
    customers_for,
    demand_fraction,
    fulfillment_delta,
    jround,
    reservation_price,
)
from spicebot.strategy.adaptive import _EPS, _coarse_to_fine
from spicebot.strategy.baseline import BaselineAgent
from spicebot.strategy.forecast import best_price, total_willing

#: Candidate prices of the plan: more than this many whole prices between cost and the one-tick
#: best price (goods that cost thousands) are thinned to about this many, evenly.
_PLAN_PRICES = 32
#: A rating within this distance of a bound is treated as being on it (ratings are doubles).
_AT_BOUND = 1e-6
#: Rival prices tried when a rating change is read: every whole price up to this many, otherwise
#: about this many spread evenly, and then the exact one between two neighbours by halving.
_READING_PRICES = 96
#: Halvings of the interval between two neighbouring prices: 1/256 of the step.
_READING_HALVINGS = 8
#: The middle of an interval, as a weight of its two ends.
_MIDDLE = 0.5
#: A store whose rating falls by more than this share of the empty-shelf penalty per tick is taken to
#: have nothing to sell: its rating does not depend on the zone's prices.
_EMPTY_SHELF_SHARE = 0.5


@dataclass(slots=True)
class PricingKnowledge:
    """What this module learned in a game that would still be true in the next round on the same
    map with the same settings. Not carried yet: it is reset with the rest of the state."""

    #: store id -> average rating change per tick it showed (its price against the zone, in effect).
    drift: dict[int, float] = field(default_factory=dict)
    #: our store id -> the last planned price path (prices of the plan's steps, soonest first).
    path: dict[int, list[int]] = field(default_factory=dict)
    #: our store id -> weighted sums (weight, x, y, xx, xy) of our price x and the price its rivals
    #: seemed to charge y: the slope says how far the field follows our price.
    response: dict[int, list[float]] = field(default_factory=dict)
    #: Last tick seen: with a game length that is only bounded, the next round's bound.
    last_tick: int = -1


@dataclass(slots=True)
class _Seller:
    """A store of another team in one of our zones, as the plan projects it."""

    zone: int  # index of the zone among our store's zones
    rating: float
    drift: float  # rating change per tick it has been showing
    weight: float  # share of its sales made in this zone; 0 if our price cannot move its rating


@dataclass(slots=True)
class _Model:
    """One store and its zones for the plan: everything per tick, per customer or per rating point."""

    grid: list[int]  # candidate prices, ascending
    margin: list[float]  # profit per customer and tick at each price
    gain: list[float]  # our rating change per tick at each price, goods for every customer
    shift: list[list[float]]  # zone -> change of a rival's rating per tick at each price
    hold: float  # value of a rating point at the top per customer: what a dearer price would earn
    rating: float
    populations: list[int]
    siblings: list[float]  # zone -> ratings of our other stores there
    sellers: list[_Seller]
    steps: int
    span: float  # ticks per step
    low: float
    high: float


@dataclass(slots=True)
class _View:
    """What the plan says about one store on one tick."""

    key: tuple[Any, ...]
    own_value: float  # credits per rating point of ours
    zone_values: list[float]  # zone -> credits per unit of rating change of the rivals there
    reference: list[float | None]  # zone -> average price there if we keep our price
    rival_price: float
    current: int  # the price the field has seen from us
    response: float  # credits the rivals follow per credit of ours
    path: list[int]


class PricingMixin:
    """Overrides of the pricing decisions; ``self.cfg`` is an ``ApexPredatorConfig``."""

    def __init__(self, cfg: Any) -> None:
        super().__init__(cfg)  # type: ignore[call-arg]
        self._pricing_reset()

    def _pricing_reset(self) -> None:
        self.pricing_knowledge = PricingKnowledge()
        self._pricing_ratings: dict[int, float] = {}  # every owned store's rating on the last tick seen
        self._pricing_views: dict[int, _View] = {}
        self._pricing_values: dict[int, tuple[float, list[float]]] = {}  # our store id -> the last values
        self._pricing_view_tick = -1
        self.pricing_errors = 0
        #: tick -> our store id -> what the plan held (only with ``pricing_trace``; arena probes read it).
        self.pricing_trace: dict[int, dict[int, dict[str, Any]]] = {}

    # ------------------------------------------------------------------ every tick

    def actions(self, obs: Observation) -> Sequence[Any]:
        cfg = self.cfg  # type: ignore[attr-defined]
        if obs.phase == PHASE_PLAYING and (cfg.pricing_plan or cfg.pricing_defend):
            if obs.tick < self._last_tick:  # type: ignore[attr-defined]
                self._pricing_reset()  # a new game with the same agent object
            self._pricing_watch(obs)
        return super().actions(obs)  # type: ignore[misc]

    def _pricing_watch(self, obs: Observation) -> None:
        """Keep, for every store that has an owner, the rating change per tick it shows."""
        know = self.pricing_knowledge
        memory = self.cfg.pricing_drift_memory  # type: ignore[attr-defined]
        consecutive = know.last_tick + 1 == obs.tick
        ratings: dict[int, float] = {}
        for store_id, store in obs.stores.items():
            if store.owner is None:
                continue
            ratings[store_id] = store.rating
            before = self._pricing_ratings.get(store_id)
            if before is None or not consecutive:
                continue
            change = store.rating - before
            old = know.drift.get(store_id)
            know.drift[store_id] = change if old is None else memory * old + (1.0 - memory) * change
        self._pricing_ratings = ratings
        know.last_tick = obs.tick

    def _learn_rival_prices(self, obs: Observation, memos: Any) -> None:
        if self.cfg.pricing_exact_reading:  # type: ignore[attr-defined]
            self._pricing_read_rivals(obs, memos)
        else:
            super()._learn_rival_prices(obs, memos)  # type: ignore[misc]
        if not self.cfg.pricing_plan:  # type: ignore[attr-defined]
            return
        p = obs.params
        keep = self.cfg.pricing_response_memory  # type: ignore[attr-defined]
        for store_id, memo in memos.items():
            own, store = obs.own.get(store_id), obs.stores.get(store_id)
            seen = self._rival_price.get(store_id)  # type: ignore[attr-defined]
            if own is None or store is None or seen is None or memo.tick + 1 != obs.tick or own.price != memo.price:
                continue
            if not p.min_rating + _AT_BOUND < store.rating < p.max_rating - _AT_BOUND:
                continue  # no reading on this tick: the belief is an old one
            sums = self.pricing_knowledge.response.setdefault(store_id, [0.0, 0.0, 0.0, 0.0, 0.0])
            x, y = float(memo.price), float(seen)
            for i, term in enumerate((1.0, x, y, x * x, x * y)):
                sums[i] = keep * sums[i] + term

    def _pricing_read_rivals(self, obs: Observation, memos: Any) -> None:
        """``AdaptiveAgent._learn_rival_prices`` with the equation solved instead of fitted.

        The price term of our rating change is a function of the price rivals charge that rises,
        peaks and falls back to zero near the price nobody pays (dear rivals sell nothing and
        leave the zone average to us). A positive reading therefore has two solutions; the fit of
        ``enhanced_v3`` takes whichever whole price comes closest and jumps to the far one every
        few ticks (measured: its zone average is 1 to 3 credits too high over the first 300 ticks,
        docs/apex/pricing.md). Here the solution on the rising branch is taken, between whole
        prices, which for a store with one zone is the zone's true average."""
        cfg = self.cfg  # type: ignore[attr-defined]
        if cfg.rating_weight <= 0 or self._exploring():  # type: ignore[attr-defined]
            return
        p = obs.params
        top = math.ceil(reservation_price(p.demand_elasticity_k, obs.wholesale_mean))
        for store_id, memo in memos.items():
            own, store = obs.own.get(store_id), obs.stores.get(store_id)
            if own is None or store is None or memo.tick + 1 != obs.tick or own.price != memo.price:
                continue
            if not any(memo.rivals) or top <= 1:
                continue
            fraction = demand_fraction(memo.price, p.demand_elasticity_k, obs.wholesale_mean)
            demand = [min(jround(pool * fraction), pool) for pool in memo.pools]
            willing = sum(demand)
            sold = memo.stock - own.stock
            allowed = max(cfg.rival_reading_units, cfg.rival_reading_tolerance * sold)
            if sold <= 0 or abs(sold - min(willing, memo.stock)) > allowed:
                continue  # sales did not go as modelled: no clean reading of the price signal
            if store.rating <= p.min_rating + _EPS:
                continue  # on the floor: the change says nothing
            observed = store.rating - memo.rating - fulfillment_delta(willing, sold, p)

            def term(candidate: float, memo: Any = memo, sold: int = sold, demand: Sequence[int] = demand) -> float:
                return self._price_term(obs, memo.price, sold, demand, memo.rivals, candidate)  # type: ignore[attr-defined,no-any-return]

            solved = self._pricing_solve(term, observed, top)
            if solved is None:
                continue
            previous = self._rival_price.get(store_id)  # type: ignore[attr-defined]
            if store.rating >= p.max_rating - _EPS:
                # At the top the change is cut off: the true one was at least what is seen, so the
                # rivals charge at least ``solved``. That bound alone never moves a store that charges
                # the dearest price holding the top under its belief (the bound is then the belief
                # itself), so the belief also creeps up by ``pricing_top_step`` a tick: once it is too
                # high the price follows, the rating dips under the top for a tick (by about
                # 0.05 x step / price) and the next reading is exact again. This is how a store
                # that holds the top finds out that its zone has moved up. It creeps only while our
                # price tests it (the bound is within a step of the belief): a store that sits well
                # under the hold price learns nothing at the top, and its belief stays where it is.
                step = cfg.pricing_top_step
                if cfg.pricing_top_reading and (previous is None or previous <= solved + step):
                    self._rival_price[store_id] = max(previous or solved, solved) + step  # type: ignore[attr-defined]
                continue
            keep = cfg.pricing_reading_memory if previous is not None else 0.0
            self._rival_price[store_id] = keep * (previous or 0.0) + (1.0 - keep) * solved  # type: ignore[attr-defined]

    @staticmethod
    def _pricing_solve(term: Any, observed: float, top: int) -> float | None:
        """The rival price in ``1..top`` at which ``term`` equals ``observed``, on the branch where
        ``term`` rises with the price; the peak if the reading is above anything the model shows."""
        stride = max(1, math.ceil(top / _READING_PRICES))
        tried = list(range(1, top + 1, stride))
        values = [term(float(c)) for c in tried]
        peak = max(range(len(tried)), key=values.__getitem__)
        if values[peak] == 0 and min(values) == 0:
            return None  # no rival sells at any price: nothing to solve
        if observed >= values[peak]:
            return float(tried[peak])
        reached = next(i for i in range(peak + 1) if values[i] >= observed)
        if reached == 0:
            return float(tried[0])
        low, high = float(tried[reached - 1]), float(tried[reached])
        for _ in range(_READING_HALVINGS):
            middle = _MIDDLE * (low + high)
            if term(middle) >= observed:
                high = middle
            else:
                low = middle
        return _MIDDLE * (low + high)

    def _pricing_cash_short(self, obs: Observation, store_id: int, units: int) -> bool:
        """Whether cash cannot pay the longest contract for the units a plan asks for beyond what
        this store's contracts already deliver. Supply then signs shorter contracts, and every
        unit costs more (measured: +1.5 per unit over the first 100 ticks); how much to buy with
        scarce cash is left as ``enhanced_v3`` has it."""
        cfg = self.cfg  # type: ignore[attr-defined]
        contracts = [c for c in obs.contracts if c.store_id == store_id]
        needed = units - self._pipeline(obs, contracts)  # type: ignore[attr-defined]
        if needed <= 0:
            return False
        unlimited = BaselineAgent._duration(self, obs)  # type: ignore[arg-type]
        budget = math.floor(obs.balance * cfg.max_cash_share)
        affordable = self._duration(obs, needed, budget)  # type: ignore[attr-defined]
        return unlimited is not None and affordable is not None and affordable < unlimited

    def _pricing_response(self, store_id: int) -> float:
        """Credits the rivals of a store follow for each credit of ours: the slope of the price
        they seemed to charge on the price we charged, drawn towards ``pricing_field_response``
        while our price has not moved enough to tell."""
        cfg = self.cfg  # type: ignore[attr-defined]
        prior, doubt = cfg.pricing_field_response, cfg.pricing_response_doubt
        sums = self.pricing_knowledge.response.get(store_id)
        if sums is None or sums[0] <= 0:
            return prior
        weight, sx, sy, sxx, sxy = sums
        spread = max(0.0, sxx - sx * sx / weight)
        together = sxy - sx * sy / weight
        return max(0.0, (together + doubt * prior) / (spread + doubt))

    def _pricing_floor(self, unit_cost: float, rival_price: float) -> int:
        """The lowest price considered: cost plus the margin of ``enhanced_v3`` and, on top, no
        further below the price the rivals seem to charge than ``pricing_max_discount``. A deeper
        cut is a bet that they keep their prices; if they follow, it buys no rating and drags the
        whole zone down (and the slide that follows is what ``_pricing_response`` measures)."""
        cfg = self.cfg  # type: ignore[attr-defined]
        floor = max(1, math.ceil(unit_cost * (1.0 + cfg.min_margin)))
        return max(floor, math.ceil(rival_price * (1.0 - cfg.pricing_max_discount)))

    # ------------------------------------------------------------------ the zone as the server computes it

    def _pricing_field(
        self, obs: Observation, rivals: Sequence[Sequence[Any]], rival_price: float
    ) -> list[tuple[int, float, float]]:
        """Per zone: how many other stores sell, their units and their revenue, if rivals charge
        ``rival_price`` (our own other stores: their price). The rivals' side of
        ``AdaptiveAgent._price_term``, which does not depend on the price we try."""
        k, mean = obs.params.demand_elasticity_k, obs.wholesale_mean
        out: list[tuple[int, float, float]] = []
        for others in rivals:
            competing, units, value = 0, 0.0, 0.0
            for rival in others:
                their_price = rival_price if rival.price is None else float(rival.price)
                their_units = min(rival.pool, jround(rival.pool * demand_fraction(their_price, k, mean)))  # type: ignore[arg-type]
                if their_units > 0:
                    competing += 1
                    units += their_units
                    value += their_units * their_price
            out.append((competing, units, value))
        return out

    @staticmethod
    def _pricing_change(
        obs: Observation,
        price: int,
        stock: int | None,
        pools: Sequence[int],
        rivals_side: Sequence[tuple[int, float, float]],
    ) -> tuple[float, list[float | None], int]:
        """(our rating change, average price per zone, units customers want) at ``price``: the
        arithmetic of ``AdaptiveAgent._rating_change``, which it must match."""
        p = obs.params
        fraction = demand_fraction(price, p.demand_elasticity_k, obs.wholesale_mean)
        demand = [min(jround(pool * fraction), pool) for pool in pools]
        willing = sum(demand)
        sold = willing if stock is None else min(willing, stock)
        averages: list[float | None] = [None] * len(demand)
        term = 0.0
        if sold > 0:
            for zone, (ours, (competing, their_units, their_value)) in enumerate(
                zip(allocate_stock(sold, demand), rivals_side, strict=True)
            ):
                if ours <= 0:
                    continue
                average = (float(ours) * price + their_value) / (float(ours) + their_units)
                if competing and average > 0:
                    term += ours / sold * (average - price) / average * p.rating_delta_scale
                    averages[zone] = average
        return fulfillment_delta(willing, sold, p) + term, averages, willing

    # ------------------------------------------------------------------ the plan

    def _pricing_model(
        self,
        obs: Observation,
        store_id: int,
        pools: Sequence[int],
        unit_cost: float,
        rivals: Sequence[Sequence[Any]],
        rival_price: float,
        response: float,
    ) -> tuple[_Model, list[float | None], int] | None:
        cfg = self.cfg  # type: ignore[attr-defined]
        p = obs.params
        store = obs.stores[store_id]
        length = obs.playing_ticks if obs.playing_ticks is not None else cfg.assumed_ticks
        remaining = length - obs.tick - 1
        customers = self._customers(obs, store_id)  # type: ignore[attr-defined]
        free = best_price(
            pools,
            stock=None,
            unit_cost=unit_cost,
            params=p,
            wholesale_mean=obs.wholesale_mean,
            max_price=MAX_RETAIL_PRICE,
        )
        if remaining <= 0 or customers <= 0 or free is None or store.zone_ids is None:
            return None
        floor = self._pricing_floor(unit_cost, rival_price)
        top = free[0]
        if floor >= top:
            return None
        stride = max(1, math.ceil((top - floor) / _PLAN_PRICES))
        grid = sorted({*range(floor, top, stride), top})

        own = obs.own.get(store_id)
        current = own.price if own is not None and own.price is not None else top
        current = min(top, max(floor, current))
        scale = p.rating_delta_scale
        steady = self._pricing_field(obs, rivals, rival_price)
        _, reference, _ = self._pricing_change(obs, current, None, pools, steady)
        margin: list[float] = []
        gain: list[float] = []
        shift: list[list[float]] = [[] for _ in pools]
        for price in grid:
            theirs = rival_price + response * (price - current)
            side = steady if response == 0 else self._pricing_field(obs, rivals, max(1.0, theirs))
            change, averages, willing = self._pricing_change(obs, price, None, pools, side)
            gain.append(change)
            margin.append(willing * (price - unit_cost) / customers)
            for zone, (was, now) in enumerate(zip(reference, averages, strict=True)):
                moved = was is not None and now is not None
                shift[zone].append(scale * (rival_price / was - theirs / now) if moved else 0.0)  # type: ignore[operator]

        # The dearest price that does not lose rating and, per point of rating, what the next price
        # up earns: at the top the store alternates between the two, so that is the rate of exchange.
        holding = max((i for i, g in enumerate(gain) if g >= 0), default=-1)
        if holding < 0:
            hold = math.inf  # no price holds the rating: nothing caps the value of a point
        elif holding + 1 < len(grid) and gain[holding + 1] < gain[holding]:
            hold = max(0.0, (margin[holding + 1] - margin[holding]) / (gain[holding] - gain[holding + 1]))
        else:
            hold = 0.0

        full_service = max(0.0, 1.0 - p.fulfillment_target) * p.fulfillment_reward_scale
        empty_shelf = -p.fulfillment_target * p.stockout_penalty_scale
        drift = self.pricing_knowledge.drift
        populations: list[int] = []
        siblings: list[float] = []
        sellers: list[_Seller] = []
        for index, zone_id in enumerate(sorted(store.zone_ids)):
            zone = obs.zones[zone_id]
            populations.append(zone.population)
            ours = 0.0
            for other_id in zone.store_ids:
                other = obs.stores.get(other_id)
                if other is None or other.owner is None or other_id == store_id:
                    continue
                if other.owner == obs.me:
                    ours += other.rating
                    continue
                shown = drift.get(other_id, full_service)
                bound = other.rating >= p.max_rating - _AT_BOUND or other.rating <= p.min_rating + _AT_BOUND
                selling = shown > empty_shelf * _EMPTY_SHELF_SHARE
                weight = 0.0 if bound or not selling else self._pricing_share(obs, other_id, zone_id)
                sellers.append(_Seller(index, other.rating, shown, weight))
            siblings.append(ours)
        if not sellers:
            return None
        steps = max(1, min(cfg.pricing_plan_steps, remaining))
        model = _Model(
            grid, margin, gain, shift, hold, store.rating, populations, siblings, sellers,
            steps, remaining / steps, p.min_rating, p.max_rating,
        )  # fmt: skip
        return model, reference, current

    @staticmethod
    def _pricing_share(obs: Observation, store_id: int, zone_id: int) -> float:
        """Share of a store's customers that live in ``zone_id`` (1 for a store with one zone)."""
        store = obs.stores[store_id]
        if store.zone_ids is None or len(store.zone_ids) <= 1:
            return 1.0
        here, everywhere = 0.0, 0.0
        for served in store.zone_ids:
            zone = obs.zones.get(served)
            if zone is None:
                continue
            owned = [obs.stores[i] for i in zone.store_ids if i in obs.stores and obs.stores[i].owner is not None]
            count = customers_for(zone.population, store.rating, sum(s.rating for s in owned), len(owned))
            everywhere += count
            if served == zone_id:
                here += count
        return here / everywhere if everywhere > 0 else 1.0

    def _pricing_sweep(
        self, model: _Model, path: list[int], *, improve: bool
    ) -> tuple[list[int], float, list[float]]:
        """One forward-backward sweep. Forward: our rating and the rivals' under ``path`` (indices
        into the grid, one per step). Backward: the value of a rating point of ours and of each
        rival at every step and, with ``improve``, the best price of each step given those values.
        Returns the path, the value of a point of ours now and, per zone, the value of one unit of
        rating change of its rivals now."""
        weight = self.cfg.pricing_value_weight  # type: ignore[attr-defined]
        rival_weight = self.cfg.pricing_rival_weight  # type: ignore[attr-defined]
        steps, span, low, high = model.steps, model.span, model.low, model.high
        sellers, gain, margin, shift = model.sellers, model.gain, model.margin, model.shift
        zones = range(len(model.populations))
        own = [model.rating]
        theirs = [[s.rating for s in sellers]]
        stuck: list[list[bool]] = []
        for step in range(steps):
            at = path[step]
            own.append(min(high, max(low, own[-1] + span * gain[at])))
            now, after, flags = theirs[-1], [], []
            for i, s in enumerate(sellers):
                rating = now[i] + span * (s.drift + s.weight * shift[s.zone][at])
                flags.append(rating >= high or rating <= low)
                after.append(min(high, max(low, rating)))
            theirs.append(after)
            stuck.append(flags)

        path = list(path)
        value = 0.0
        their_value = [0.0] * len(sellers)
        zone_value = [0.0 for _ in zones]
        for step in range(steps - 1, -1, -1):
            rating, ratings = own[step], theirs[step]
            totals = [rating + model.siblings[z] for z in zones]
            for i, s in enumerate(sellers):
                totals[s.zone] += ratings[i]
            customers = sum(model.populations[z] * rating / totals[z] for z in zones if totals[z] > 0)
            if improve:
                headroom = (high - rating) / span
                best, best_at = -math.inf, path[step]
                for at, change in enumerate(gain):
                    worth = customers * margin[at] + weight * (
                        value * min(change, headroom) + sum(zone_value[z] * shift[z][at] for z in zones)
                    )
                    if worth >= best:  # ties go to the dearer price
                        best, best_at = worth, at
                # One price at a time: the values were computed for the old path, and a path
                # replaced wholesale overshoots (a low path makes rating look worthless, the
                # dear path that follows makes it look precious, and so on for ever).
                path[step] += (best_at > path[step]) - (best_at < path[step])
            flow = span * margin[path[step]]
            reaches_top = own[step + 1] >= high - _AT_BOUND
            later = min(value, customers * model.hold) if reaches_top else value
            value = later + flow * sum(
                model.populations[z] * (totals[z] - rating - model.siblings[z]) / (totals[z] * totals[z])
                for z in zones
                if totals[z] > 0
            )
            zone_value = [0.0 for _ in zones]
            for i, s in enumerate(sellers):
                total = totals[s.zone]
                lost = flow * model.populations[s.zone] * rating / (total * total) if total > 0 else 0.0
                their_value[i] = (0.0 if stuck[step][i] else their_value[i]) - lost
                zone_value[s.zone] += rival_weight * s.weight * their_value[i]
        return path, value, zone_value

    def _pricing_view(
        self,
        obs: Observation,
        store_id: int,
        pools: Sequence[int],
        unit_cost: float,
        rivals: Sequence[Sequence[Any]],
        rival_price: float,
    ) -> _View | None:
        """The plan of one store for this tick (computed once per tick: the supply plan and the
        shelf price ask for the same one)."""
        if self._pricing_view_tick != obs.tick:
            self._pricing_views, self._pricing_view_tick = {}, obs.tick
        key = (tuple(pools), unit_cost, rival_price)
        cached = self._pricing_views.get(store_id)
        if cached is not None and cached.key == key:
            return cached
        response = self._pricing_response(store_id)
        if response >= self.cfg.pricing_follow_limit:  # type: ignore[attr-defined]
            return None  # the field follows our price: a lower one buys no rating, enhanced_v3 decides
        built = self._pricing_model(obs, store_id, pools, unit_cost, rivals, rival_price, response)
        if built is None:
            return None
        model, reference, current = built
        grid = model.grid
        own = obs.own.get(store_id)
        start = own.price if own is not None and own.price is not None else grid[-1]
        cfg = self.cfg  # type: ignore[attr-defined]
        before = self.pricing_knowledge.path.get(store_id)
        # A sweep moves each step by one price: a plan that starts from nothing needs as many
        # sweeps as there are prices, the plan of the last tick only a few.
        sweeps = cfg.pricing_plan_sweeps if before else max(cfg.pricing_plan_sweeps, len(grid))
        before = before or [start]
        path = [self._pricing_nearest(grid, before[min(i, len(before) - 1)]) for i in range(model.steps)]
        for _ in range(sweeps):
            path, _, _ = self._pricing_sweep(model, path, improve=True)
        path, own_value, zone_values = self._pricing_sweep(model, path, improve=False)
        prices = [grid[at] for at in path]
        self.pricing_knowledge.path[store_id] = prices
        # The values move slowly by nature, but a plan that just touches the top rating and one
        # that stays a hair below it value a point very differently: average over the ticks.
        earlier = self._pricing_values.get(store_id)
        if earlier is not None and len(earlier[1]) == len(zone_values):
            keep = cfg.pricing_value_memory
            own_value = keep * earlier[0] + (1.0 - keep) * own_value
            zone_values = [keep * old + (1.0 - keep) * new for old, new in zip(earlier[1], zone_values, strict=True)]
        self._pricing_values[store_id] = (own_value, zone_values)
        view = _View(key, own_value, zone_values, reference, rival_price, current, response, prices)
        self._pricing_views[store_id] = view
        if self.cfg.pricing_trace:  # type: ignore[attr-defined]
            self.pricing_trace.setdefault(obs.tick, {})[store_id] = {
                "zone_avg": dict(zip(sorted(obs.stores[store_id].zone_ids or ()), reference, strict=False)),
                "own_value": own_value,
                "zone_values": list(zone_values),
                "rival_price": rival_price,
                "response": response,
                "path": prices,
                "hold": model.hold,
            }
        return view

    @staticmethod
    def _pricing_nearest(grid: Sequence[int], price: int) -> int:
        return min(range(len(grid)), key=lambda i: abs(grid[i] - price))

    # ------------------------------------------------------------------ the decision

    def _best_for_rating(
        self,
        obs: Observation,
        store_id: int,
        pools: Sequence[int],
        stock: int | None,
        unit_cost: float,
        plan: tuple[int, int, float],
        rivals: Sequence[Sequence[Any]],
        value: float,
    ) -> tuple[int, int, float]:
        cfg = self.cfg  # type: ignore[attr-defined]
        if cfg.pricing_plan:
            try:
                planned = self._pricing_decide(obs, store_id, pools, stock, unit_cost, plan, rivals)
            except (ArithmeticError, LookupError, TypeError, ValueError):
                self.pricing_errors += 1
                planned = None
            if planned is not None:
                return planned
        if cfg.pricing_defend and stock is not None:
            # The shelf price only: the free plan (``stock is None``) sizes the supply, and a larger
            # plan on a cash-poor start signs short, dear contracts (measured: one game in six lost
            # 44% that way, half the units at 31.9 a unit in ticks 0-100).
            value *= self._pricing_defence(obs, store_id)
        return super()._best_for_rating(obs, store_id, pools, stock, unit_cost, plan, rivals, value)  # type: ignore[misc]

    def _pricing_defence(self, obs: Observation, store_id: int) -> float:
        """How much more than ``enhanced_v3`` a rating point is worth to a store that is losing rating.

        ``enhanced_v3`` values a point at ``rating_weight`` x profit per customer x customers per point
        x ticks left. A point lost on this tick is missing on every tick left, so with rivals that keep
        their prices the whole product is the value (section 1.3); the weight 0.5 was measured where
        ratings rise anyway (E43: 1.0 loses there). Next to a seller at cost the zone's average falls
        under our price, the price term is negative every tick and the store's rating bleeds (the red
        team's C1: 4.4 to 2.9 over 500 ticks). So the weight moves from ``rating_weight`` to
        ``pricing_defend_weight`` in proportion to the rating the store shows it is losing a tick, the
        whole of it once the loss equals the fulfilment reward of a served store; a store whose rating
        holds or rises keeps ``enhanced_v3``'s value exactly (factor 1). A weight under
        ``rating_weight`` does the opposite (lets a bleeding rating go and keeps the margin); both
        directions were measured (docs/apex/pricing.md, section 4.8)."""
        cfg = self.cfg  # type: ignore[attr-defined]
        p = obs.params
        drift = self.pricing_knowledge.drift.get(store_id)
        reward = max(0.0, 1.0 - p.fulfillment_target) * p.fulfillment_reward_scale
        if drift is None or drift >= 0 or reward <= 0 or cfg.rating_weight <= 0:
            return 1.0
        share = min(1.0, -drift / reward)
        weight = cfg.rating_weight + share * (cfg.pricing_defend_weight - cfg.rating_weight)
        return weight / cfg.rating_weight

    def _pricing_decide(
        self,
        obs: Observation,
        store_id: int,
        pools: Sequence[int],
        stock: int | None,
        unit_cost: float,
        plan: tuple[int, int, float],
        rivals: Sequence[Sequence[Any]],
    ) -> tuple[int, int, float] | None:
        """``AdaptiveAgent._best_for_rating`` with the plan's values: same candidates, same floor,
        same rating change; only what a rating change is worth differs."""
        cfg = self.cfg  # type: ignore[attr-defined]
        rival_price = self._rival_price.get(store_id, float(plan[0]))  # type: ignore[attr-defined]
        view = self._pricing_view(obs, store_id, pools, unit_cost, rivals, rival_price)
        if view is None:
            return None
        headroom = obs.params.max_rating - obs.stores[store_id].rating
        scale = obs.params.rating_delta_scale
        weight = cfg.pricing_value_weight
        steady = self._pricing_field(obs, rivals, rival_price)

        def worth(price: int, profit: float) -> float:
            # The price is judged as one we keep: rivals as they will be once they have seen it.
            charged = rival_price + view.response * (price - view.current)
            side = steady if view.response == 0 else self._pricing_field(obs, rivals, max(1.0, charged))
            change, averages, _ = self._pricing_change(obs, price, stock, pools, side)
            theirs = 0.0
            for zone_value, was, now in zip(view.zone_values, view.reference, averages, strict=True):
                if was is not None and now is not None:
                    theirs += zone_value * scale * (rival_price / was - charged / now)
            return profit + weight * (view.own_value * min(change, headroom) + theirs)

        def outcome(price: int) -> tuple[int, float]:
            units = total_willing(pools, price, obs.params, obs.wholesale_mean)
            if stock is not None:
                units = min(units, stock)
            return units, units * (price - unit_cost)

        def loss(price: int) -> tuple[float, float]:
            units, profit = outcome(price)
            if units <= 0:
                return math.inf, float(price)
            return -worth(price, profit), -float(price)

        floor = self._pricing_floor(unit_cost, rival_price)
        if stock is not None and cfg.rating_within_stock:
            floor = max(floor, self._clearing_price(obs, pools, stock, floor, plan[0]))  # type: ignore[attr-defined]
        if floor >= plan[0]:
            return plan
        price = _coarse_to_fine(range(floor, plan[0]), loss)
        units, profit = outcome(price)
        if units > 0 and worth(price, profit) > worth(plan[0], plan[2]) + _EPS:
            if stock is None and cfg.pricing_cash_guard and self._pricing_cash_short(obs, store_id, units):
                return None
            return price, units, profit
        return plan
