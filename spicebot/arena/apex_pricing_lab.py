"""Zone laboratory of the pricing module of apex_predator (docs/apex/pricing.md).

A few stores in one or two zones, played on the real rules engine (``spicebot.rules.engine``) with
goods always on the shelf at a known unit cost. What is left of the game is exactly the pricing
problem: profit now against rating later, against rivals whose pricing rule is chosen here. It is
used to

* find the best price path against a given field (:func:`optimize_path`: coordinate ascent on a
  piecewise-constant path, every candidate played on the engine);
* play a real strategy object (``enhanced_v3``, ``apex_predator`` with any ``set``) in the same
  zone through its own ``actions`` (:class:`AgentPolicy`): its price changes are applied and its
  contracts ignored, so supply cannot blur the comparison;
* replay the zones of the real practice match (battles/*/analysis_E43.md) with the rivals' recorded
  prices and ratings (:func:`real_zone`).

    .venv/bin/python -m arena.apex_pricing_lab --list
    .venv/bin/python -m arena.apex_pricing_lab --run fixed33

Nothing here is on the bot's path.
"""

from __future__ import annotations

import argparse
import math
import random
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from arena.core import base_settings, build_agent
from spicebot.api.contract import MAX_RETAIL_PRICE
from spicebot.core.model import AuctionRules, SetPrice
from spicebot.rules.engine import Store, Supplier, TickReport, World, Zone
from spicebot.rules.formulas import GameParams, allocate_stock, demand_fraction, jround, max_contract_duration
from spicebot.sim.adapter import observe
from spicebot.strategy.forecast import best_price

#: The documented rule parameters (GameProperties.java).
DEFAULT = GameParams(1.5, 3.0, 0.8, 0.02, 0.05, 0.05, 3.0, 0.5, 5.0, 20, 0.1)
RULES = AuctionRules(100_000, 10, 250, 500, 2, 1, 1_000_000)
#: Goods on every shelf: far more than a game can sell, so no store is ever short unless told to be.
AMPLE = 10**8
#: Supplier list prices with the mean of the Sunday40 map (144 / 7, reservation price 61.7) and a
#: chosen cheapest price, which is what an agent without contracts takes as its unit cost.
SUPPLIERS = {18: (18, 18, 21, 21, 21, 21, 24), 19: (19, 19, 20, 21, 21, 22, 22), 20: (20, 20, 20, 20, 21, 21, 22)}


def rolled_overhead(duration: int, penalty_percent: int = 20) -> float:
    """Paid ticks per delivered tick of a rolled contract (AdaptiveAgent._overhead)."""
    kept = 1.0 - penalty_percent / 100.0
    if duration < 3:
        return duration / max(1, duration - 1)
    return min(duration / (duration - 1), (duration - 2 * kept) / (duration - 2))


@dataclass
class Lab:
    """A map of a few stores. ``zones``: zone id -> (population, store ids). ``teams``: store id ->
    team name (default: one team per store). ``focus`` is the store whose profit is reported."""

    zones: Mapping[int, tuple[int, tuple[int, ...]]]
    focus: int
    ticks: int = 500
    cheapest: int = 20
    params: GameParams = DEFAULT
    teams: Mapping[int, str] = field(default_factory=dict)
    start_ratings: Mapping[int, float] = field(default_factory=dict)

    @property
    def store_ids(self) -> list[int]:
        return sorted({s for _, ids in self.zones.values() for s in ids})

    def team(self, store_id: int) -> str:
        return self.teams.get(store_id, f"T{store_id}")

    @property
    def supplier_prices(self) -> tuple[int, ...]:
        return SUPPLIERS[self.cheapest]

    @property
    def reservation(self) -> float:
        return self.params.demand_elasticity_k * sum(self.supplier_prices) / len(self.supplier_prices)

    @property
    def unit_cost(self) -> float:
        longest = max_contract_duration(self.ticks, self.params.max_contract_duration_fraction)
        return self.cheapest * rolled_overhead(longest, self.params.contract_cancel_penalty_percent)

    def world(self) -> World:
        stores = [
            Store(s, f"S{s}", AMPLE, self.team(s), self.start_ratings.get(s, self.params.initial_rating), None, AMPLE)
            for s in self.store_ids
        ]
        zones = [Zone(z, f"Z{z}", pop, tuple(ids)) for z, (pop, ids) in sorted(self.zones.items())]
        suppliers = [Supplier(i + 1, f"U{i + 1}", p, AMPLE) for i, p in enumerate(self.supplier_prices)]
        teams = sorted({self.team(s) for s in self.store_ids})
        return World(self.params, playing_ticks=self.ticks, zones=zones, stores=stores, suppliers=suppliers,
                     balances=dict.fromkeys(teams, 100_000))


# --------------------------------------------------------------------------- what a tick did


def zone_sales(world: World, report: TickReport, prices: Mapping[int, int | None]) -> dict[int, dict[int, int]]:
    """zone id -> store id -> units sold there this tick, rebuilt from the tick report."""
    served: dict[int, list[int]] = {}
    for z in world.zones:
        for sid in z.store_ids:
            if world.stores[sid].owner is not None:
                served.setdefault(sid, []).append(z.id)
    k, mean = world.params.demand_elasticity_k, world.wholesale_mean
    out: dict[int, dict[int, int]] = {}
    for sid, st in report.stores.items():
        store = world.stores[sid]
        if store.owner is None or store.stock is None:
            continue
        fraction = demand_fraction(prices.get(sid) or 0, k, mean)
        demand = [min(jround(pool * fraction), pool) for pool in st.pools]
        takes = allocate_stock(store.stock + st.sold, demand)
        for zone_id, take in zip(sorted(served.get(sid, [])), takes, strict=False):
            if take > 0:
                out.setdefault(zone_id, {})[sid] = take
    return out


def zone_averages(sales: Mapping[int, Mapping[int, int]], prices: Mapping[int, int | None]) -> dict[int, float]:
    """zone id -> sales-weighted average price, for zones in which at least two stores sold."""
    out = {}
    for zone_id, by_store in sales.items():
        units = sum(by_store.values())
        if len(by_store) >= 2 and units > 0:
            out[zone_id] = sum(q * (prices.get(s) or 0) for s, q in by_store.items()) / units
    return out


# --------------------------------------------------------------------------- pricing rules


@dataclass
class Ctx:
    lab: Lab
    world: World
    store_id: int
    tick: int  # the tick about to be played
    averages: Mapping[int, float]  # last tick's true zone averages
    report: TickReport | None

    @property
    def rating(self) -> float:
        return self.world.stores[self.store_id].rating

    def zones(self) -> list[int]:
        return [z.id for z in self.world.zones if self.store_id in z.store_ids]

    def average(self) -> float | None:
        """Last tick's average over this store's zones (plain mean of the zones that have one)."""
        seen = [self.averages[z] for z in self.zones() if z in self.averages]
        return sum(seen) / len(seen) if seen else None

    def pools(self) -> list[int]:
        out = []
        for z in self.world.zones:
            if self.store_id not in z.store_ids:
                continue
            owned = [self.world.stores[i] for i in z.store_ids if self.world.stores[i].owner is not None]
            total = sum(s.rating for s in owned)
            customers = jround(z.population * self.rating / total) if total > 0 else 0
            out.append(jround(customers * self.lab.params.demand_per_customer))
        return out

    def myopic(self) -> int:
        plan = best_price(self.pools(), stock=None, unit_cost=self.lab.unit_cost, params=self.lab.params,
                          wholesale_mean=self.world.wholesale_mean, max_price=MAX_RETAIL_PRICE)
        return plan[0] if plan else math.ceil(self.lab.reservation / 2)


class Policy:
    """A pricing rule: the price for the coming tick and whether the shelf is stocked."""

    def decide(self, ctx: Ctx) -> tuple[int, bool]:
        raise NotImplementedError

    def after(self, ctx: Ctx) -> None:
        """Called after each tick (``ctx.report`` and ``ctx.averages`` are that tick's)."""


class Fixed(Policy):
    def __init__(self, price: int) -> None:
        self.price = price

    def decide(self, ctx: Ctx) -> tuple[int, bool]:
        return self.price, True


class Myopic(Policy):
    def decide(self, ctx: Ctx) -> tuple[int, bool]:
        return ctx.myopic(), True


class Script(Policy):
    """A price path: one price per ``segment`` ticks (the last one holds to the end)."""

    def __init__(self, path: Sequence[int], segment: int = 1, selling: Callable[[int], bool] | None = None) -> None:
        self.path, self.segment, self.selling = list(path), segment, selling

    def decide(self, ctx: Ctx) -> tuple[int, bool]:
        i = min(len(self.path) - 1, (ctx.tick - 1) // self.segment)
        return self.path[i], True if self.selling is None else self.selling(ctx.tick)


class _Averaging(Policy):
    """A rule that keeps a smoothed estimate of the zone average, as the OpenAI plans do from their
    own rating (here it is given the true average, which is what a clean reading yields)."""

    smoothing = 0.25

    def __init__(self) -> None:
        self.estimate: float | None = None

    def after(self, ctx: Ctx) -> None:
        seen = ctx.average()
        if seen is not None:
            self.estimate = seen if self.estimate is None else (1 - self.smoothing) * self.estimate + self.smoothing * seen


class Leader(_Averaging):
    """The leaders of the practice games: a low price until the rating is at the ceiling, then the
    dearest price that holds it (the zone average plus the fulfilment reward), never above the
    one-tick profit price."""

    def __init__(self, low: int) -> None:
        super().__init__()
        self.low = low

    def decide(self, ctx: Ctx) -> tuple[int, bool]:
        p = ctx.lab.params
        if ctx.rating < p.max_rating - 1e-9 or self.estimate is None:
            return self.low, True
        slack = (1.0 - p.fulfillment_target) * p.fulfillment_reward_scale / p.rating_delta_scale
        return max(self.low, min(ctx.myopic(), math.floor(self.estimate * (1.0 + slack)))), True


class Investor(Policy):
    """``rating_investor`` of sim/opponents/observed.py (the bots that came back to win practice game
    20, E47): 0.64 of the one-tick profit price until 45% of the game, then a straight line up to
    0.96 of it at the end."""

    low, high, until = 0.64, 0.96, 0.45

    def decide(self, ctx: Ctx) -> tuple[int, bool]:
        done = ctx.tick / ctx.lab.ticks
        ramp = max(0.0, min(1.0, (done - self.until) / (1.0 - self.until)))
        factor = self.low + (self.high - self.low) * ramp
        return max(math.ceil(ctx.lab.unit_cost), round(factor * ctx.myopic())), True


class Follower(_Averaging):
    """The price rule shared by the OpenAI plans (sim/opponents/openai_plans.py): the one-tick profit
    price, capped at a multiple of the estimated zone average that depends on the rating."""

    def __init__(self, table: Sequence[tuple[float, float]] = ((2.5, 0.96), (4.3, 1.06), (9.9, 1.08)),
                 margin: float = 0.08) -> None:
        super().__init__()
        self.table, self.margin = tuple(table), margin

    def multiplier(self, rating: float) -> float:
        return next((m for below, m in self.table if rating < below), self.table[-1][1])

    def decide(self, ctx: Ctx) -> tuple[int, bool]:
        price = float(ctx.myopic())
        if self.estimate is not None:
            price = min(price, self.estimate * self.multiplier(ctx.rating))
        return max(round(price), math.ceil(ctx.lab.unit_cost * (1.0 + self.margin))), True


class Attacker(Follower):
    """Sits ``cut`` below the zone average for ``ticks`` ticks (Vampire: 28%, BLACKOUT: 10%), never
    below cost plus a margin, then prices like a follower."""

    def __init__(self, cut: float, ticks: int = 10**9, margin: float = 0.10) -> None:
        super().__init__(margin=margin)
        self.cut, self.until = cut, ticks

    def decide(self, ctx: Ctx) -> tuple[int, bool]:
        if ctx.tick > self.until or self.estimate is None:
            return super().decide(ctx)
        return max(round(self.estimate * (1.0 - self.cut)), math.ceil(ctx.lab.unit_cost * (1.0 + self.margin))), True


class Collapsing(Policy):
    """Another rule until ``tick``; from then on an empty shelf at a price customers would pay."""

    def __init__(self, inner: Policy, tick: int) -> None:
        self.inner, self.tick = inner, tick

    def decide(self, ctx: Ctx) -> tuple[int, bool]:
        price, selling = self.inner.decide(ctx)
        return price, selling and ctx.tick < self.tick

    def after(self, ctx: Ctx) -> None:
        self.inner.after(ctx)


class AgentPolicy(Policy):
    """A real strategy object, deciding through its own ``actions``; only its prices are applied."""

    def __init__(self, spec: Mapping[str, Any], seed: int = 0) -> None:
        self.spec = dict(spec)
        self.agent = build_agent(self.spec, dict(base_settings().strategy), random.Random(seed))
        self.errors = 0
        self.ms: list[float] = []

    def decide(self, ctx: Ctx) -> tuple[int, bool]:
        team = ctx.lab.team(ctx.store_id)
        obs = observe(ctx.world, team, auction=RULES, reveal_game_length=False)
        started = time.perf_counter()
        actions = list(self.agent.actions(obs))
        self.ms.append(1000.0 * (time.perf_counter() - started))
        for action in actions:
            if isinstance(action, SetPrice):
                ctx.world.set_price(team, action.store_id, action.price)
        price = ctx.world.stores[ctx.store_id].price
        return (price if price is not None else MAX_RETAIL_PRICE), True


# --------------------------------------------------------------------------- playing


@dataclass
class Outcome:
    profit: float
    rows: list[dict[str, Any]]  # per tick: price, rating, sold, customers, average (focus store)
    ratings: dict[int, float]
    profits: dict[int, float]

    def at(self, tick: int) -> dict[str, Any]:
        return self.rows[min(len(self.rows), tick) - 1]

    def phase(self, lo: int, hi: int) -> dict[str, float]:
        rows = self.rows[lo:hi]
        units = sum(r["sold"] for r in rows) or 1
        avg = [r["average"] for r in rows if r["average"]]
        return {
            "price": sum(r["sold"] * r["price"] for r in rows) / units,
            "average": sum(avg) / len(avg) if avg else 0.0,
            "units": units / max(1, len(rows)),
            "customers": sum(r["customers"] for r in rows) / max(1, len(rows)),
            "profit": sum(r["profit"] for r in rows) / max(1, len(rows)),
            "rating": rows[-1]["rating"] if rows else 0.0,
        }


def play(lab: Lab, policies: Mapping[int, Policy], *, exogenous: Mapping[int, Callable[[int], float]] | None = None,
         record: bool = True) -> Outcome:
    """One game of ``lab.ticks`` ticks. ``exogenous``: store id -> rating by tick, written over the
    engine's rating after every tick (a rival replayed from a recorded match)."""
    world = lab.world()
    cost = lab.unit_cost
    profits = dict.fromkeys(policies, 0.0)
    rows: list[dict[str, Any]] = []
    averages: dict[int, float] = {}
    report: TickReport | None = None
    focus_zones = [z.id for z in world.zones if lab.focus in z.store_ids]
    for tick in range(1, lab.ticks + 1):
        for sid, policy in policies.items():
            price, selling = policy.decide(Ctx(lab, world, sid, tick, averages, report))
            store = world.stores[sid]
            store.price = int(price)
            if not selling:
                store.stock = 0
            elif not store.stock:
                store.stock = AMPLE
        prices = {sid: world.stores[sid].price for sid in policies}
        report = world.step()
        sales = zone_sales(world, report, prices)
        averages = zone_averages(sales, prices)
        for sid in policies:
            st = report.stores[sid]
            profits[sid] += st.sold * ((prices[sid] or 0) - cost)
        if exogenous:
            for sid, path in exogenous.items():
                world.stores[sid].rating = path(tick)
        for sid, policy in policies.items():
            policy.after(Ctx(lab, world, sid, tick, averages, report))
        if record:
            st = report.stores[lab.focus]
            own_sales = {z: sales.get(z, {}).get(lab.focus, 0) for z in focus_zones}
            weight = sum(own_sales.values())
            seen = [(own_sales[z], averages[z]) for z in focus_zones if z in averages and own_sales[z] > 0]
            rows.append({
                "tick": tick, "price": prices[lab.focus], "rating": world.stores[lab.focus].rating,
                "sold": st.sold, "willing": st.willing, "customers": sum(st.customers),
                "profit": st.sold * ((prices[lab.focus] or 0) - cost),
                # what the rating formula sees: the harmonic mean of the zone averages, weighted by our sales
                "average": (sum(q for q, _ in seen) / sum(q / a for q, a in seen)) if seen and weight else None,
                "zone_avg": dict(averages),
                "prices": dict(prices), "ratings": {s: world.stores[s].rating for s in policies},
                "sold_all": {s: report.stores[s].sold for s in policies},
            })
    return Outcome(profits[lab.focus], rows, {s: world.stores[s].rating for s in policies}, profits)


def optimize_path(lab: Lab, rivals: Callable[[], Mapping[int, Policy]], *, segment: int = 25,
                  start: Sequence[int] | None = None, sweeps: int = 12,
                  exogenous: Mapping[int, Callable[[int], float]] | None = None,
                  selling: Callable[[int], bool] | None = None) -> tuple[list[int], float]:
    """The best piecewise-constant price path of the focus store against ``rivals`` (a factory: the
    rules keep state), by coordinate ascent with steps of 4, 2 and 1 credits from several starts.
    Not proven optimal: a local optimum of a smooth problem, which is what it is used as."""
    count = math.ceil(lab.ticks / segment)
    low = math.ceil(lab.unit_cost) + 1
    high = math.floor(lab.reservation) - 1

    def value(path: Sequence[int]) -> float:
        policies = {**rivals(), lab.focus: Script(path, segment, selling)}
        return play(lab, policies, exogenous=exogenous, record=False).profit

    middle = round((lab.reservation + lab.unit_cost) / 2)
    starts = [list(start)] if start is not None else [[middle] * count, [middle - 6] * count]
    best_path: list[int] = []
    best = -math.inf
    for path in starts:
        path = [min(high, max(low, p)) for p in path]
        current = value(path)
        for _ in range(sweeps):
            improved = False
            for step in (4, 2, 1):
                for i in range(count):
                    for delta in (-step, step):
                        trial = list(path)
                        trial[i] = min(high, max(low, trial[i] + delta))
                        if trial[i] == path[i]:
                            continue
                        v = value(trial)
                        if v > current + 1e-6:
                            path, current, improved = trial, v, True
            if not improved:
                break
        if current > best:
            best_path, best = path, current
    return best_path, best


# --------------------------------------------------------------------------- the real match


def _interpolate(marks: Sequence[int], values: Sequence[float]) -> Callable[[int], float]:
    def at(tick: int) -> float:
        if tick <= marks[0]:
            return values[0]
        for (a, va), (b, vb) in zip(zip(marks, values, strict=True), zip(marks[1:], values[1:], strict=True),
                                     strict=False):
            if tick <= b:
                return va + (vb - va) * (tick - a) / (b - a)
        return values[-1]
    return at


#: Ticks of the store tables in battles/20261206-010025-enhanced_v2-Byte_M3_Pro/analysis_E43.md.
REAL_MARKS = (2, 5, 10, 20, 35, 50, 75, 100, 150, 200, 250, 300, 350, 400, 450, 499)
#: (price, rating, units sold) at those ticks, copied from that file. Zone 10: our Outpost 21 with
#: Andrei 20% #04 (also in zone 12) and Echipa 14 #20, which stops supplying after tick 200.
REAL_ZONE10 = {
    21: [(47, 3.00, 44), (31, 3.00, 95), (30, 3.04, 99), (38, 3.08, 76), (32, 3.10, 95), (30, 3.17, 101),
         (31, 3.26, 99), (31, 3.33, 98), (33, 3.45, 91), (34, 3.56, 86), (34, 3.64, 88), (37, 3.70, 94),
         (39, 3.74, 99), (40, 3.75, 91), (40, 3.75, 87), (40, 3.73, 83)],
    4: [(54, 3.00, 44), (51, 2.97, 60), (51, 2.90, 59), (38, 2.71, 120), (41, 2.71, 105), (39, 2.73, 115),
        (31, 2.73, 150), (31, 2.77, 147), (32, 2.80, 136), (32, 2.93, 135), (33, 3.06, 133), (33, 3.36, 166),
        (34, 3.69, 198), (34, 4.06, 212), (35, 4.43, 215), (35, 4.79, 224)],
    20: [(62, 3.00, 0), (31, 3.04, 96), (31, 3.07, 97), (32, 3.14, 97), (32, 3.23, 98), (30, 3.29, 106),
         (29, 3.44, 111), (29, 3.59, 112), (31, 3.91, 110), (31, 4.19, 112), (31, 3.95, 0), (31, 1.95, 0),
         (31, 0.50, 0), (31, 0.50, 0), (31, 0.50, 0), (31, 0.50, 0)],
}
#: Zones 3 and 7: our Outpost 22 with Q Jumper #01 (zone 3, stops after tick 250), Diana 1 #19
#: (zone 7), Ioan 1 #26 (zone 3, closed at 1,000,000 on some early ticks), Andrei 5% #29 (zone 3),
#: Andrei 70% #34 (zone 7) and our own adaptive bot's #37 (zone 7).
REAL_ZONE3_7 = {
    22: [(33, 3.00, 82), (30, 3.00, 188), (29, 3.04, 196), (30, 3.10, 192), (32, 3.17, 181), (28, 3.25, 208),
         (29, 3.38, 202), (30, 3.48, 195), (32, 3.62, 180), (34, 3.75, 165), (35, 3.83, 154), (37, 3.89, 143),
         (39, 4.00, 140), (40, 4.08, 135), (40, 4.18, 134), (42, 4.25, 121)],
    1: [(62, 3.00, 0), (32, 3.03, 92), (33, 3.06, 90), (33, 3.12, 93), (34, 3.18, 90), (32, 3.22, 97),
        (32, 3.23, 94), (33, 3.24, 88), (33, 3.32, 85), (32, 3.44, 86), (34, 3.60, 79), (34, 2.91, 0),
        (34, 0.91, 0), (34, 0.50, 0), (34, 0.50, 0), (34, 0.50, 0)],
    19: [(53, 3.00, 25), (52, 2.93, 27), (33, 2.90, 79), (28, 2.96, 93), (30, 3.05, 88), (27, 3.16, 97),
         (27, 3.33, 99), (27, 3.52, 101), (28, 3.95, 104), (30, 4.37, 103), (32, 4.72, 100), (34, 5.00, 94),
         (40, 5.00, 72), (40, 5.00, 70), (40, 5.00, 68), (40, 5.00, 66)],
    26: [(62, 3.00, 0), (62, 2.96, 0), (50, 2.94, 68), (62, 2.88, 0), (54, 2.78, 39), (32, 2.79, 159),
         (28, 3.02, 189), (28, 3.21, 195), (30, 3.56, 193), (31, 3.91, 195), (32, 4.24, 195), (34, 4.53, 206),
         (35, 4.80, 232), (39, 4.93, 197), (40, 4.97, 182), (39, 5.00, 188)],
    29: [(56, 3.00, 37), (46, 2.94, 62), (56, 2.87, 36), (36, 2.79, 162), (43, 2.85, 116), (31, 2.93, 192),
         (31, 2.94, 188), (31, 3.06, 191), (32, 3.30, 189), (32, 3.54, 192), (33, 3.78, 190), (33, 4.04, 197),
         (43, 4.19, 137), (34, 4.52, 212), (35, 4.89, 211), (35, 5.00, 212)],
    34: [(30, 3.00, 218), (30, 3.04, 222), (31, 3.08, 218), (31, 3.15, 221), (31, 3.19, 220), (31, 3.22, 220),
         (31, 3.26, 216), (31, 3.28, 212), (32, 3.32, 198), (32, 3.44, 197), (33, 3.62, 196), (33, 3.86, 220),
         (34, 4.16, 218), (36, 4.46, 207), (39, 4.72, 186), (40, 4.94, 181)],
    37: [(33, 3.00, 39), (28, 2.97, 95), (28, 3.02, 97), (30, 3.08, 91), (26, 3.20, 104), (28, 3.28, 98),
         (28, 3.42, 98), (30, 3.52, 93), (32, 3.69, 86), (34, 3.77, 78), (35, 3.89, 74), (36, 3.97, 70),
         (38, 4.11, 65), (39, 4.30, 63), (41, 4.47, 57), (41, 4.59, 58)],
}


def real_zone(which: str) -> tuple[Lab, dict[int, Policy], dict[int, Callable[[int], float]], list[int]]:
    """A zone of the real practice match: the lab, the rivals as recorded (prices as scripts, an
    empty shelf where they sold nothing), their recorded ratings and our own recorded price path."""
    if which == "zone10":
        table, zones, focus = REAL_ZONE10, {10: (382, (4, 20, 21))}, 21
    elif which == "zone3_7":
        table, zones, focus = REAL_ZONE3_7, {3: (505, (1, 22, 26, 29)), 7: (469, (19, 22, 34, 37))}, 22
    else:
        raise ValueError(which)
    lab = Lab(zones, focus, ticks=500, cheapest=20)
    rivals: dict[int, Policy] = {}
    ratings: dict[int, Callable[[int], float]] = {}
    own: list[int] = []
    for sid, rows in table.items():
        price = _interpolate(REAL_MARKS, [min(r[0], 62) for r in rows])
        sold = _interpolate(REAL_MARKS, [float(r[2]) for r in rows])
        path = [round(price(t)) for t in range(1, lab.ticks + 1)]
        if sid == focus:
            own = path
            continue
        rivals[sid] = Script(path, 1, selling=lambda t, sold=sold: sold(t) > 0.5)
        ratings[sid] = _interpolate(REAL_MARKS, [r[1] for r in rows])
    return lab, rivals, ratings, own


# --------------------------------------------------------------------------- experiments


def _describe(name: str, out: Outcome, base: float | None, ticks: int) -> str:
    marks = [m for m in (100, 200, 300, 400) if m < ticks] + [ticks]
    third = ticks // 5
    phases = [out.phase(0, third), out.phase(third, 3 * third), out.phase(3 * third, ticks)]
    rel = f"{100 * (out.profit / base - 1):+6.1f}%" if base else "       "
    return (f"  {name:26s} profit {out.profit:10.0f} {rel}  rating " + " ".join(f"{out.at(m)['rating']:.2f}" for m in marks)
            + "  price/avg by phase " + "  ".join(f"{p['price']:.1f}/{p['average']:.1f}" for p in phases)
            + "  customers " + "/".join(f"{p['customers']:.0f}" for p in phases))


V3 = {"kind": "spicebot", "strategy": "enhanced_v3"}
APEX = {"kind": "spicebot", "strategy": "apex_predator"}


def _field(kind: str, ids: Sequence[int]) -> Callable[[], dict[int, Policy]]:
    """Rival line-ups by name: fixedNN, leaderNN, followers, attackNN (one attacker NN% under the
    average, the rest followers), myopic, mixed, collapse (one rival empties at tick 200), investors."""
    def make() -> dict[int, Policy]:
        if kind.startswith("fixed"):
            return {i: Fixed(int(kind[5:])) for i in ids}
        if kind.startswith("leader"):
            return {i: Leader(int(kind[6:])) for i in ids}
        if kind == "followers":
            return {i: Follower() for i in ids}
        if kind.startswith("attack"):
            cut = int(kind[6:]) / 100.0
            return {i: (Attacker(cut) if n == 0 else Follower()) for n, i in enumerate(ids)}
        if kind == "myopic":
            return {i: Myopic() for i in ids}
        if kind == "mixed":
            kinds: list[Callable[[], Policy]] = [lambda: Leader(31), Follower, lambda: Fixed(36), lambda: Attacker(0.10, 230)]
            return {i: kinds[n % len(kinds)]() for n, i in enumerate(ids)}
        if kind == "investors":
            return {i: Investor() for i in ids}
        if kind == "collapse":
            return {i: (Collapsing(Fixed(33), 200) if n == 0 else Fixed(33)) for n, i in enumerate(ids)}
        if kind == "v3":
            return {i: AgentPolicy(V3, seed=i) for i in ids}
        if kind == "apex":
            return {i: AgentPolicy(APEX, seed=i) for i in ids}
        raise ValueError(kind)
    return make


def compare(lab: Lab, rivals: Callable[[], Mapping[int, Policy]], arms: Mapping[str, Mapping[str, Any] | Policy | None],
            *, optimum: bool = True, segment: int = 25,
            exogenous: Mapping[int, Callable[[int], float]] | None = None) -> dict[str, Outcome]:
    """Play each arm (an agent spec, a rule, or ``None`` for the optimized path) in the focus seat."""
    outcomes: dict[str, Outcome] = {}
    base = None
    if optimum:
        started = time.time()
        path, _ = optimize_path(lab, rivals, segment=segment, exogenous=exogenous)
        outcomes["best path"] = play(lab, {**rivals(), lab.focus: Script(path, segment)}, exogenous=exogenous)
        base = outcomes["best path"].profit
        print(_describe("best path", outcomes["best path"], None, lab.ticks) + f"   [{time.time() - started:.0f} s]")
        print("    path: " + " ".join(str(p) for p in path))
    for name, arm in arms.items():
        policy = arm if isinstance(arm, Policy) else AgentPolicy(arm or V3)
        outcomes[name] = play(lab, {**rivals(), lab.focus: policy}, exogenous=exogenous)
        note = ""
        if isinstance(policy, AgentPolicy) and policy.ms:
            ms = sorted(policy.ms)
            note = f"   [decision ms mean {sum(ms) / len(ms):.1f} p99 {ms[int(0.99 * (len(ms) - 1))]:.1f} max {ms[-1]:.1f}]"
        print(_describe(name, outcomes[name], base, lab.ticks) + note)
    return outcomes


def main() -> int:
    ap = argparse.ArgumentParser(description="Zone laboratory of the pricing module")
    ap.add_argument("--field", action="append", default=[], help="rival line-up(s): fixed33, leader31, followers, "
                    "attack28, myopic, mixed, collapse, v3, apex")
    ap.add_argument("--stores", type=int, default=4, help="stores in the zone, ours included")
    ap.add_argument("--population", type=int, default=470)
    ap.add_argument("--ticks", type=int, default=500)
    ap.add_argument("--cheapest", type=int, default=20, choices=sorted(SUPPLIERS))
    ap.add_argument("--two-zone", action="store_true", help="our store also serves a second zone with other rivals")
    ap.add_argument("--real", action="append", default=[], choices=("zone10", "zone3_7"))
    ap.add_argument("--arm", action="append", default=[], help="name=JSON spec of an agent to play in the focus seat")
    ap.add_argument("--no-optimum", action="store_true")
    ap.add_argument("--segment", type=int, default=25)
    args = ap.parse_args()
    import json

    arms: dict[str, Mapping[str, Any] | Policy | None] = {"enhanced_v3": V3, "myopic": Myopic()}
    for item in args.arm:
        name, _, spec = item.partition("=")
        arms[name] = json.loads(spec)
    for kind in args.field:
        rival_ids = list(range(2, args.stores + 1))
        zones: dict[int, tuple[int, tuple[int, ...]]] = {1: (args.population, (1, *rival_ids))}
        if args.two_zone:
            others = [10 + i for i in rival_ids]
            zones[2] = (args.population, (1, *others))
            rival_ids += others
        lab = Lab(zones, 1, ticks=args.ticks, cheapest=args.cheapest)
        print(f"\n## field {kind}: {args.stores} stores, population {args.population}, {args.ticks} ticks, "
              f"unit cost {lab.unit_cost:.2f}, reservation {lab.reservation:.2f}{', two zones' if args.two_zone else ''}")
        compare(lab, _field(kind, rival_ids), arms, optimum=not args.no_optimum, segment=args.segment)
    for which in args.real:
        lab, rivals, ratings, own = real_zone(which)
        print(f"\n## real match, {which}: rivals' prices and ratings as recorded (unit cost {lab.unit_cost:.2f})")
        compare(lab, lambda rivals=rivals: rivals, {"as played (v2)": Script(own), **arms},
                optimum=not args.no_optimum, segment=args.segment, exogenous=ratings)
    return 0


if __name__ == "__main__":
    sys.exit(main())
