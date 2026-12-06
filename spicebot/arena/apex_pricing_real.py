"""The pricing module of apex_predator against the full exports of real practice matches
(battles/exports/<match>/: every store's price, sales per zone and rating at every tick).

    python -m arena.apex_pricing_real rules   <match dir> ...   # do the server's ratings follow our formulas?
    python -m arena.apex_pricing_real recon   <match dir> ...   # zone averages and rival prices from public data
    python -m arena.apex_pricing_real rating  <match dir> ...   # what rating was worth to each team
    python -m arena.apex_pricing_real replay  <match dir> --team "Diana 1" [--arm name=JSON ...]

``replay`` puts a strategy in the seat of one real store: every other store of the map charges what
it charged and has on its shelf what it had, tick by tick, on the real rules engine; their ratings
then follow from the rules, ours included. The rivals would have reacted to another price of ours:
the replay cannot know how. Nothing here is on the bot's path.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import statistics
import sys
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from arena.apex_pricing_lab import (
    AMPLE,
    DEFAULT,
    AgentPolicy,
    Ctx,
    rolled_overhead,
    zone_sales,
)
from spicebot.rules.engine import Store, Supplier, TickReport, World, Zone
from spicebot.rules.formulas import GameParams, fulfillment_delta, max_contract_duration

#: Prices from here up are a closed shelf (the bots use 1,000,000 or twice the reservation price).
CLOSED = 500


@dataclass(frozen=True, slots=True)
class Row:
    """One store on one tick. ``rating`` and ``stock`` are missing on ticks the capture skipped."""

    rating: float | None
    price: int | None
    stock: int | None  # after the tick's sales
    sold: int
    demanded: int
    revenue: int


@dataclass
class Match:
    name: str
    ticks: int
    suppliers: tuple[int, ...]
    zones: dict[int, tuple[int, tuple[int, ...]]]  # zone id -> (population, store ids)
    owner: dict[int, str]  # store id -> team (owned stores only)
    shelf: dict[int, int]
    rows: dict[int, dict[int, Row]]  # store id -> tick -> row
    by_zone: dict[int, dict[int, dict[int, tuple[int, int, int]]]]  # tick -> zone -> store -> (sold, demanded, revenue)
    scores: dict[str, int]
    start_cash: dict[str, int]  # team -> balance when the playing phase begins (after the auction)
    params: GameParams = DEFAULT
    zones_of: dict[int, tuple[int, ...]] = field(default_factory=dict)

    @property
    def reservation(self) -> float:
        return self.params.demand_elasticity_k * sum(self.suppliers) / len(self.suppliers)

    @property
    def unit_cost(self) -> float:
        """The long-run cost of a unit: the cheapest list price on a rolled longest contract."""
        longest = max_contract_duration(self.ticks, self.params.max_contract_duration_fraction)
        return min(self.suppliers) * rolled_overhead(longest, self.params.contract_cancel_penalty_percent)

    def team_cost(self, team: str) -> float:
        """What a unit SOLD cost the team, everything in: goods, penalties, what was left over.
        (Cash at the start + revenue - final score) / units sold."""
        stores = [s for s, o in self.owner.items() if o == team]
        sold = sum(r.sold for s in stores for r in self.rows[s].values())
        revenue = sum(r.revenue for s in stores for r in self.rows[s].values())
        return (self.start_cash[team] + revenue - self.scores[team]) / sold if sold else math.nan

    def average(self, zone_id: int, tick: int) -> float | None:
        """The zone's sales-weighted average price on a tick (two sellers at least), from the sales table."""
        sold = {s: v for s, v in self.by_zone.get(tick, {}).get(zone_id, {}).items() if v[0] > 0}
        units = sum(v[0] for v in sold.values())
        return sum(v[2] for v in sold.values()) / units if len(sold) >= 2 and units > 0 else None

    def teams(self) -> list[str]:
        return sorted(self.scores, key=lambda t: -self.scores[t])


def _rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _int(text: str | None) -> int | None:
    return int(float(text)) if text not in ("", None) else None


def load(directory: str | Path) -> Match:
    d = Path(directory)
    status = json.loads((d / "game.json").read_text(encoding="utf-8"))["status"]
    suppliers = tuple(int(r["PRICE_PER_UNIT"]) for r in _rows(d / "db/suppliers.csv"))
    population = {int(r["ID"]): int(r["POPULATION"]) for r in _rows(d / "db/zones.csv")}
    members: dict[int, list[int]] = defaultdict(list)
    for r in _rows(d / "db/zone_stores.csv"):
        members[int(r["ZONE_ID"])].append(int(r["STORE_ID"]))
    # The price in force on tick t is the last change made BEFORE t (checked against revenue/sold
    # on every store-tick of the four exports: 67,322 of 67,322). The ``price`` column of
    # stores_by_tick.csv is a snapshot that sometimes already shows the next tick's price.
    changes: dict[int, list[tuple[int, int, int]]] = defaultdict(list)
    for r in _rows(d / "db/price_changes.csv"):
        changes[int(r["STORE_ID"])].append((int(r["TICK"]), int(r["ID"]), int(r["PRICE"])))
    rows: dict[int, dict[int, Row]] = defaultdict(dict)
    owner: dict[int, str] = {}
    shelf: dict[int, int] = {}
    raw = _rows(d / "stores_by_tick.csv")
    raw.sort(key=lambda r: (int(r["store_id"]), int(r["tick"])))
    cursor: dict[int, tuple[int, int | None]] = {}
    for r in raw:
        sid, tick = int(r["store_id"]), int(r["tick"])
        if r["owner"]:
            owner[sid] = r["owner"]
        shelf[sid] = int(r["shelf"])
        rating = float(r["rating"]) if r["rating"] else None
        listed = sorted(changes.get(sid, ()))
        at, price = cursor.get(sid, (0, None))
        while at < len(listed) and listed[at][0] < tick:
            price = listed[at][2]
            at += 1
        cursor[sid] = (at, price)
        rows[sid][tick] = Row(rating, price, _int(r["stock_after_tick"]), _int(r["sold"]) or 0,
                              _int(r["demanded"]) or 0, _int(r["revenue"]) or 0)
    by_zone: dict[int, dict[int, dict[int, tuple[int, int, int]]]] = defaultdict(lambda: defaultdict(dict))
    for r in _rows(d / "db/sales.csv"):
        by_zone[int(r["TICK"])][int(r["ZONE_ID"])][int(r["STORE_ID"])] = (
            int(r["ITEMS_SOLD"]), int(r["ITEMS_DEMANDED"]), int(r["REVENUE"]))
    last: dict[str, int] = {}
    first: dict[str, int] = {}
    for r in sorted(_rows(d / "teams_by_tick.csv"), key=lambda r: int(r["tick"])):
        last[r["team"]] = int(float(r["score"]))
        first.setdefault(r["team"], int(float(r["balance"])))
    zones = {z: (population[z], tuple(sorted(ids))) for z, ids in members.items() if z in population}
    zones_of: dict[int, list[int]] = defaultdict(list)
    for z, (_, ids) in sorted(zones.items()):
        for s in ids:
            zones_of[s].append(z)
    return Match(d.name, int(status["playingTicks"]), suppliers, zones, owner, shelf, dict(rows), by_zone, last,
                 first, zones_of={s: tuple(z) for s, z in zones_of.items()})


# --------------------------------------------------------------------------- rules against the truth


def expected_change(m: Match, store_id: int, tick: int) -> float | None:
    """The rating change of a store on a tick by our formulas, from the server's own sales table."""
    row = m.rows[store_id].get(tick)
    if row is None or row.price is None:
        return None
    p = m.params
    change = fulfillment_delta(row.demanded, row.sold, p)
    if row.sold > 0:
        for zone_id in m.zones_of.get(store_id, ()):
            mine = m.by_zone.get(tick, {}).get(zone_id, {}).get(store_id)
            average = m.average(zone_id, tick)
            if mine is None or mine[0] <= 0 or average is None:
                continue
            change += mine[0] / row.sold * (average - row.price) / average * p.rating_delta_scale
    return change


def check_rules(m: Match) -> dict[str, Any]:
    """Compare every observed one-tick rating change with the formula."""
    errors: list[float] = []
    worst: tuple[float, int, int] = (0.0, 0, 0)
    for store_id in m.owner:
        for tick in range(2, m.ticks + 1):
            now, before = m.rows[store_id].get(tick), m.rows[store_id].get(tick - 1)
            if now is None or before is None or now.rating is None or before.rating is None:
                continue
            change = expected_change(m, store_id, tick)
            if change is None:
                continue
            predicted = min(m.params.max_rating, max(m.params.min_rating, before.rating + change))
            error = abs(predicted - now.rating)
            errors.append(error)
            if error > worst[0]:
                worst = (error, store_id, tick)
    errors.sort()
    return {"pairs": len(errors), "within_1e-9": sum(e < 1e-9 for e in errors) / max(1, len(errors)),
            "within_1e-4": sum(e < 1e-4 for e in errors) / max(1, len(errors)),
            "p99": errors[int(0.99 * (len(errors) - 1))] if errors else None, "worst": worst}


# --------------------------------------------------------------------------- reconstruction


def reconstruct(m: Match, store_id: int, tick: int) -> dict[str, Any] | None:
    """What a team that sees only public ratings and its own shop can say about tick ``tick``:
    the average price of its zone(s) and the price of each rival there. Returns ``None`` if the
    store has no clean reading on that tick (no sale, a rating on a bound, a missing capture)."""
    p = m.params
    kappa = p.rating_delta_scale
    full = (1.0 - p.fulfillment_target) * p.fulfillment_reward_scale
    now, before = m.rows[store_id].get(tick), m.rows[store_id].get(tick - 1)
    if now is None or before is None or now.rating is None or before.rating is None or now.price is None:
        return None
    if now.sold <= 0 or not p.min_rating + 1e-9 < now.rating < p.max_rating - 1e-9:
        return None
    zones = m.zones_of.get(store_id, ())
    term = now.rating - before.rating - fulfillment_delta(now.demanded, now.sold, p)
    out: dict[str, Any] = {"zones": zones, "term": term, "rivals": {}}
    if abs(1.0 - term / kappa) < 1e-12:
        return None
    # One number comes out of our own rating: the harmonic mean of the zone averages, weighted by our sales.
    out["average"] = now.price / (1.0 - term / kappa)
    if len(zones) != 1:
        return out
    average = out["average"]
    for other in m.zones[zones[0]][1]:
        if other == store_id or other not in m.owner:
            continue
        theirs, was = m.rows[other].get(tick), m.rows[other].get(tick - 1)
        if theirs is None or was is None or theirs.rating is None or was.rating is None:
            continue
        change = theirs.rating - was.rating
        single = len(m.zones_of.get(other, ())) == 1
        if not p.min_rating + 1e-9 < theirs.rating < p.max_rating - 1e-9:
            kind, price = "bound", None
        elif abs(change) < 1e-12:
            kind, price = "closed", None  # no sale and nobody wanted to buy: a closed shelf
        elif change < -0.5 * p.fulfillment_target * p.stockout_penalty_scale:
            kind, price = "empty", None  # wanted and not served
        elif not single:
            kind, price = "two zones", average * (1.0 - (change - full) / kappa)
        else:
            price = average * (1.0 - (change - full) / kappa)  # if it served everyone who came
            kind = "exact" if abs(price - round(price)) < 1e-6 else "partial"
        out["rivals"][other] = (kind, price)
    return out


def score_reconstruction(m: Match) -> dict[str, Any]:
    """Every owned store as the observer, every tick: inferred against real."""
    avg_one: list[float] = []
    avg_two: list[float] = []
    kinds: dict[str, int] = defaultdict(int)
    exact_err: list[float] = []
    partial_err: list[float] = []
    two_err: list[float] = []
    readings = ticks = 0
    for store_id in m.owner:
        zones = m.zones_of.get(store_id, ())
        for tick in range(2, m.ticks + 1):
            if m.rows[store_id].get(tick) is None:
                continue
            ticks += 1
            seen = reconstruct(m, store_id, tick)
            if seen is None:
                continue
            readings += 1
            row = m.rows[store_id][tick]
            if len(zones) == 1:
                truth = m.average(zones[0], tick)
                if truth is not None:
                    avg_one.append(abs(seen["average"] - truth))
            else:
                parts = [(m.by_zone[tick][z].get(store_id, (0, 0, 0))[0], m.average(z, tick)) for z in zones]
                parts = [(q, a) for q, a in parts if q > 0 and a is not None]
                if parts and sum(q for q, _ in parts) == row.sold:
                    harmonic = sum(q for q, _ in parts) / sum(q / a for q, a in parts)  # type: ignore[operator]
                    avg_two.append(abs(seen["average"] - harmonic))
            for other, (kind, price) in seen["rivals"].items():
                kinds[kind] += 1
                real = m.rows[other][tick]
                if price is None or real.price is None or real.sold <= 0:
                    continue
                (exact_err if kind == "exact" else two_err if kind == "two zones" else partial_err).append(
                    abs(price - real.price))

    def summary(errors: list[float], tolerance: float) -> dict[str, Any] | None:
        if not errors:
            return None
        errors.sort()
        return {"n": len(errors), f"within_{tolerance}": round(sum(e <= tolerance for e in errors) / len(errors), 4),
                "median": round(errors[len(errors) // 2], 4), "p90": round(errors[int(0.9 * (len(errors) - 1))], 3),
                "max": round(errors[-1], 3)}

    return {"store_ticks": ticks, "clean_readings": readings,
            "zone_average_one_zone": summary(avg_one, 0.01), "zone_average_two_zones_harmonic": summary(avg_two, 0.01),
            "rival_kinds": dict(kinds), "rival_price_exact": summary(exact_err, 0.5),
            "rival_price_partial": summary(partial_err, 0.5), "rival_price_two_zones": summary(two_err, 0.5)}


# --------------------------------------------------------------------------- what rating was worth


def customers(m: Match, store_id: int, tick: int) -> float:
    """Customers of a store on a tick, from the ratings (or the start rating before the first capture)."""
    total = 0.0
    for zone_id in m.zones_of.get(store_id, ()):
        population, ids = m.zones[zone_id]
        ratings = {}
        for s in ids:
            if s not in m.owner:
                continue
            row = m.rows[s].get(tick)
            ratings[s] = row.rating if row is not None and row.rating is not None else None
        if ratings.get(store_id) is None or any(v is None for v in ratings.values()):
            return math.nan
        total += population * ratings[store_id] / sum(ratings.values())  # type: ignore[arg-type,operator]
    return total


def rating_table(m: Match, top: int = 6, extra: Sequence[str] = ()) -> list[dict[str, Any]]:
    """Per team: prices, ratings and customers by phase, and what a customer of the start earned."""
    out = []
    names = [*m.teams()[:top], *[t for t in extra if t in m.scores and t not in m.teams()[:top]]]
    phases = ((2, 50), (51, 150), (151, 300), (301, m.ticks))
    for team in names:
        stores = [s for s, o in m.owner.items() if o == team]
        start = sum(customers(m, s, 1) for s in stores)
        rec: dict[str, Any] = {"team": team, "score": m.scores[team], "stores": len(stores), "start_customers": round(start)}
        for a, b in phases:
            sold = sum(m.rows[s][t].sold for s in stores for t in range(a, b + 1) if t in m.rows[s])
            revenue = sum(m.rows[s][t].revenue for s in stores for t in range(a, b + 1) if t in m.rows[s])
            wanted = sum(m.rows[s][t].demanded for s in stores for t in range(a, b + 1) if t in m.rows[s])
            cust = [sum(customers(m, s, t) for s in stores) for t in range(a, b + 1)]
            cust = [c for c in cust if not math.isnan(c)]
            averages, weights = [], []
            for s in stores:
                for t in range(a, b + 1):
                    for z in m.zones_of.get(s, ()):
                        q = m.by_zone.get(t, {}).get(z, {}).get(s, (0, 0, 0))[0]
                        avg = m.average(z, t)
                        if q > 0 and avg is not None:
                            averages.append(avg * q)
                            weights.append(q)
            rating = [m.rows[s][b].rating for s in stores if m.rows[s].get(b) and m.rows[s][b].rating is not None]
            rec[f"{a}-{b}"] = {
                "price": round(revenue / sold, 1) if sold else None,
                "zone": round(sum(averages) / sum(weights), 1) if weights else None,
                "units": round(sold / (b - a + 1)),
                "served": round(sold / wanted, 3) if wanted else None,
                "share": round(statistics.fmean(cust) / start, 3) if cust and start else None,
                "rating": round(statistics.fmean(rating), 2) if rating else None,
            }
        gross = sum(r.revenue - r.sold * m.unit_cost for s in stores for r in m.rows[s].values())
        rec["gross_per_start_customer"] = round(gross / start) if start else None
        rec["unit_cost"] = round(m.team_cost(team), 2)
        rec["start_cash"] = m.start_cash[team]
        rec["score_per_start_customer"] = round((m.scores[team] - m.start_cash[team]) / start) if start else None
        out.append(rec)
    return out


# --------------------------------------------------------------------------- do real rivals follow?


def rivals_average(m: Match, store_id: int, tick: int) -> float | None:
    """Sales-weighted price of the other stores in a store's zones on a tick."""
    units = revenue = 0
    for zone_id in m.zones_of.get(store_id, ()):
        for other, (sold, _, money) in m.by_zone.get(tick, {}).get(zone_id, {}).items():
            if other != store_id and sold > 0:
                units += sold
                revenue += money
    return revenue / units if units > 0 else None


def following(m: Match, first: int = 60) -> list[dict[str, Any]]:
    """Per team with two stores: does the price of each store follow its own zone? The two stores
    share the team's rule, cash and clock, so the DIFFERENCE between their prices can only come
    from what differs between their zones: regress it on the difference between the prices their
    zone-mates charged the tick before (slope 1: the store follows its zone; 0: it does not look),
    and on the difference between their own ratings (a rule that prices by its own rating)."""
    out = []
    for team in m.teams():
        stores = sorted(s for s, o in m.owner.items() if o == team)
        if len(stores) != 2:
            continue
        a, b = stores
        xs, ys, rs = [], [], []
        for tick in range(first, m.ticks + 1):
            ra, rb = m.rows[a].get(tick), m.rows[b].get(tick)
            qa, qb = m.rows[a].get(tick - 1), m.rows[b].get(tick - 1)
            fa, fb = rivals_average(m, a, tick - 1), rivals_average(m, b, tick - 1)
            if None in (ra, rb, qa, qb, fa, fb) or ra.price is None or rb.price is None:  # type: ignore[union-attr]
                continue
            if ra.sold <= 0 or rb.sold <= 0 or qa.rating is None or qb.rating is None:  # type: ignore[union-attr]
                continue
            xs.append(fa - fb)  # type: ignore[operator]
            ys.append(float(ra.price - rb.price))  # type: ignore[union-attr]
            rs.append(qa.rating - qb.rating)  # type: ignore[union-attr]
        if len(xs) < 100:
            continue
        slope, share = _slope(xs, ys)
        by_rating, share_rating = _slope(rs, ys)
        out.append({"team": team, "score": m.scores[team], "ticks": len(xs), "slope_on_zone": round(slope, 2),
                    "explained": round(share, 2), "spread_of_zone_gap": round(statistics.pstdev(xs), 2),
                    "spread_of_price_gap": round(statistics.pstdev(ys), 2),
                    "slope_on_own_rating": round(by_rating, 2), "explained_by_rating": round(share_rating, 2)})
    return out


def _slope(xs: Sequence[float], ys: Sequence[float]) -> tuple[float, float]:
    """Least-squares slope of y on x (with an intercept) and the share of variance it explains."""
    mx, my = statistics.fmean(xs), statistics.fmean(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    syy = sum((y - my) ** 2 for y in ys)
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys, strict=True))
    if sxx <= 0:
        return 0.0, 0.0
    return sxy / sxx, (sxy * sxy / (sxx * syy) if syy > 0 else 0.0)


# --------------------------------------------------------------------------- replay in a real seat


def recorded(m: Match, store_id: int, tick: int) -> tuple[int, int]:
    """A store as recorded on a tick: (price, what was on its shelf as far as it matters)."""
    row = m.rows[store_id].get(tick)
    if row is None:
        return CLOSED, 0
    if row.price is None:
        # No price set yet: the server (like our engine) counts the whole pool as wanting to
        # buy, and the empty shelf costs the store its rating.
        return 0, row.sold
    # Everybody was served (and would be if a few more came), or the shelf was what was sold.
    return min(row.price, CLOSED), (AMPLE if row.sold >= row.demanded else row.sold)


def supplier_list(m: Match, cheapest: int) -> tuple[int, ...]:
    """List prices with the match's own mean (the reservation price must not move) whose cheapest
    is ``cheapest``: the seat then pays, and knows it pays, about what its real owner paid."""
    count, total = len(m.suppliers), sum(m.suppliers)
    cheapest = min(cheapest, total // count)
    rest, others = total - 2 * cheapest, count - 2
    base, extra = divmod(rest, others)
    return (cheapest, cheapest, *[base + (1 if i < extra else 0) for i in range(others)])


def seat_cost(m: Match, cheapest: int) -> float:
    """The long-run cost of a unit in a seat: ``cheapest`` on a rolled longest contract."""
    longest = max_contract_duration(m.ticks, m.params.max_contract_duration_fraction)
    return min(supplier_list(m, cheapest)) * rolled_overhead(longest, m.params.contract_cancel_penalty_percent)


def seat_world(m: Match, suppliers: Sequence[int] | None = None) -> World:
    stores = [
        Store(s, f"S{s}", AMPLE, m.owner.get(s), m.params.initial_rating, None, 0)
        for s in sorted(m.shelf)
    ]
    zones = [Zone(z, f"Z{z}", pop, ids) for z, (pop, ids) in sorted(m.zones.items())]
    listed = [Supplier(i + 1, f"U{i + 1}", price, AMPLE) for i, price in enumerate(suppliers or m.suppliers)]
    teams = sorted(set(m.owner.values()))
    return World(m.params, playing_ticks=m.ticks, zones=zones, stores=stores, suppliers=listed,
                 balances=dict.fromkeys(teams, 100_000))


PHASES = ((2, 50), (51, 150), (151, 300), (301, 10**9))


@dataclass
class Seat:
    profit: float = 0.0
    rows: list[dict[str, Any]] = field(default_factory=list)
    belief: list[tuple[float, float]] = field(default_factory=list)  # (believed, real) price of the rivals

    def phase(self, a: int, b: int) -> dict[str, float]:
        rows = [r for r in self.rows if a <= r["tick"] <= b]
        units = sum(r["sold"] for r in rows) or 1
        return {"price": sum(r["sold"] * r["price"] for r in rows) / units, "units": units / max(1, len(rows)),
                "rating": rows[-1]["rating"] if rows else 0.0, "profit": sum(r["profit"] for r in rows)}

    def total(self, start: int) -> float:
        return sum(r["profit"] for r in self.rows if r["tick"] >= start)

    def belief_error(self) -> tuple[int, float, float] | None:
        if not self.belief:
            return None
        errors = [b - t for b, t in self.belief]
        return len(errors), statistics.fmean(errors), statistics.fmean(abs(e) for e in errors)


class _SeatLab:
    """What a lab policy asks of its lab, for a seat in a real match."""

    def __init__(self, m: Match, cost: float) -> None:
        self.m, self.params, self.unit_cost, self.focus = m, m.params, cost, 0
        self.reservation = m.reservation
        self.ticks = m.ticks

    def team(self, store_id: int) -> str:
        return self.m.owner[store_id]


def replay(m: Match, *, agents: Mapping[str, AgentPolicy] | None = None,
           scripts: Mapping[int, Sequence[int]] | None = None, segment: int = 25, start: int = 1,
           cheapest: int | None = None, record: bool = True,
           check: Callable[[int, World, TickReport], None] | None = None) -> dict[int, Seat]:
    """Play the whole map on the rules engine. Every store charges what it charged and has what
    it had, except the seats: the stores of the teams in ``agents`` (one strategy object decides
    all the stores of its team) and the stores in ``scripts`` (a price per ``segment`` ticks).
    From tick ``start`` a seat has goods without limit; before it, it is as recorded too."""
    agents, scripts = agents or {}, scripts or {}
    world = seat_world(m, supplier_list(m, cheapest) if cheapest is not None else None)
    cost = seat_cost(m, cheapest) if cheapest is not None else m.unit_cost
    lab = _SeatLab(m, cost)
    team_stores = {team: sorted(s for s, o in m.owner.items() if o == team) for team in agents}
    seats = {s: Seat() for stores in team_stores.values() for s in stores} | {s: Seat() for s in scripts}
    live: set[int] = set()  # seats already taken over: the world keeps their price and their goods
    report: TickReport | None = None
    truth: dict[int, float] = {}
    order = sorted(m.owner)
    for tick in range(1, m.ticks + 1):
        prices: dict[int, int] = {}
        for sid in order:
            if sid not in live:
                store = world.stores[sid]
                store.price, store.stock = recorded(m, sid, tick)
        for team, policy in agents.items():
            if tick < start:
                continue  # the strategy joins at ``start`` and sees a game already under way
            stores = team_stores[team]
            for sid in stores:
                if sid not in live:
                    # Goods without limit from here on, counted down by the engine as they sell:
                    # the strategy reads its sales off its stock.
                    world.stores[sid].stock = AMPLE
                    live.add(sid)
            lab.focus = stores[0]
            policy.decide(Ctx(lab, world, stores[0], tick, {}, report))  # type: ignore[arg-type]
            believed = getattr(policy.agent, "_rival_price", {})
            for sid in stores:
                if sid in truth and sid in believed:
                    seats[sid].belief.append((float(believed[sid]), truth[sid]))
        for sid, path in scripts.items():
            if tick >= start:
                world.stores[sid].price = path[min(len(path) - 1, (tick - start) // segment)]
                world.stores[sid].stock = AMPLE
                live.add(sid)
        for sid in order:
            prices[sid] = world.stores[sid].price or 0
        report = world.step()
        if check is not None:
            check(tick, world, report)
        if agents:
            sales = zone_sales(world, report, prices)
            truth = {}
            for sid in seats:
                units = revenue = 0
                for zone_id in m.zones_of.get(sid, ()):
                    for other, sold in sales.get(zone_id, {}).items():
                        if other != sid and sold > 0:
                            units += sold
                            revenue += sold * prices[other]
                if units > 0:
                    truth[sid] = revenue / units
        for sid, seat in seats.items():
            st = report.stores[sid]
            gain = st.sold * (prices[sid] - cost)
            seat.profit += gain
            if record:
                seat.rows.append({"tick": tick, "price": prices[sid], "sold": st.sold, "willing": st.willing,
                                  "rating": world.stores[sid].rating, "profit": gain,
                                  "customers": sum(st.customers)})
    return seats


def check_replay(m: Match) -> dict[str, Any]:
    """Replay every store as recorded and compare the engine's ratings and sales with the server's."""
    rating_err: list[float] = []
    sold_err: list[int] = []

    def check(tick: int, world: World, report: TickReport) -> None:
        for sid in m.owner:
            row = m.rows[sid].get(tick)
            if row is None:
                continue
            sold_err.append(abs(report.stores[sid].sold - row.sold))
            if row.rating is not None:
                rating_err.append(abs(world.stores[sid].rating - row.rating))

    replay(m, check=check)
    rating_err.sort()
    return {"store_ticks": len(sold_err), "sales_equal": round(sum(e == 0 for e in sold_err) / max(1, len(sold_err)), 4),
            "ratings_compared": len(rating_err),
            "rating_within_1e-9": round(sum(e < 1e-9 for e in rating_err) / max(1, len(rating_err)), 4),
            "rating_max_error": rating_err[-1] if rating_err else None}


def as_played(m: Match, store_id: int, cost: float) -> Seat:
    """What the real owner earned in the seat at ``cost`` per unit sold, from the server's own tables."""
    seat = Seat()
    for tick in range(1, m.ticks + 1):
        row = m.rows[store_id].get(tick)
        if row is None:
            continue
        gain = row.revenue - row.sold * cost
        seat.profit += gain
        seat.rows.append({"tick": tick, "price": min(row.price or 0, CLOSED), "sold": row.sold,
                          "willing": row.demanded, "rating": row.rating if row.rating is not None else math.nan,
                          "profit": gain, "customers": customers(m, store_id, tick)})
    return seat


def best_path(m: Match, store_id: int, *, cheapest: int, start: int = 1, segment: int = 25,
              begin: Sequence[int] | None = None, sweeps: int = 6) -> tuple[list[int], float]:
    """The best price path of one seat with every other store as recorded: coordinate ascent on a
    price per ``segment`` ticks, steps of 4, 2 and 1. It knows the whole future of the zone; a
    bound for a pricing policy in that seat, not a policy."""
    count = math.ceil((m.ticks - start + 1) / segment)
    cost = seat_cost(m, cheapest)
    low, high = math.ceil(cost) + 1, math.floor(m.reservation) - 1

    def value(path: Sequence[int]) -> float:
        return replay(m, scripts={store_id: path}, segment=segment, start=start, cheapest=cheapest,
                      record=False)[store_id].profit

    middle = round((m.reservation + cost) / 2)
    path = [min(high, max(low, p)) for p in (begin or [middle - 5] * count)]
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
    return path, current


def _show_seat(name: str, seat: Seat, base: float | None, m: Match, start: int) -> str:
    phases = [seat.phase(a, min(b, m.ticks)) for a, b in PHASES]
    total = seat.total(start)
    rel = f"{100 * (total / base - 1):+6.1f}%" if base else "       "
    line = (f"  {name:20s} {total:10.0f} {rel}  price " + " ".join(f"{p['price']:5.1f}" for p in phases)
            + "  units/t " + " ".join(f"{p['units']:4.0f}" for p in phases)
            + "  rating " + " ".join(f"{p['rating']:.2f}" for p in phases)
            + "  profit " + " ".join(f"{p['profit'] / 1000:5.0f}k" for p in phases))
    belief = seat.belief_error()
    if belief:
        line += f"  rivals' price believed-real: mean {belief[1]:+.2f}, abs {belief[2]:.2f} (n={belief[0]})"
    return line


V3 = {"kind": "spicebot", "strategy": "enhanced_v3"}


def replay_team(m: Match, team: str, arms: Mapping[str, Mapping[str, Any]], *, start: int, best: bool,
                segment: int = 25) -> dict[str, Any]:
    stores = sorted(s for s, o in m.owner.items() if o == team)
    real_cost = m.team_cost(team)
    cheapest = max(min(m.suppliers), round(real_cost / rolled_overhead(
        max_contract_duration(m.ticks, m.params.max_contract_duration_fraction),
        m.params.contract_cancel_penalty_percent)))
    cost = seat_cost(m, cheapest)
    print(f"\n  {team}: stores {stores}; a unit sold cost it {real_cost:.2f} all in; the seat pays {cost:.2f} "
          f"(list {supplier_list(m, cheapest)}); policies decide from tick {start}, goods without limit from then")
    out: dict[str, Any] = {"team": team, "cost": cost, "stores": {}}
    played = {sid: as_played(m, sid, cost) for sid in stores}
    runs: dict[str, dict[int, Seat]] = {}
    for name, spec in arms.items():
        policy = AgentPolicy(spec, seed=stores[0])
        runs[name] = replay(m, agents={team: policy}, start=start, cheapest=cheapest)
        errors = getattr(policy.agent, "pricing_errors", 0)
        ms = sorted(policy.ms)
        print(f"    {name}: decision ms mean {statistics.fmean(ms):.1f}, p99 {ms[int(0.99 * (len(ms) - 1))]:.1f}, "
              f"max {ms[-1]:.1f}; errors caught {errors}")
    for sid in stores:
        zones = m.zones_of[sid]
        mates = sorted({s for z in zones for s in m.zones[z][1] if s in m.owner and s != sid})
        print(f"   store {sid}: zones {zones}, population {[m.zones[z][0] for z in zones]}, zone-mates "
              + ", ".join(f"{s}:{m.owner[s]}" for s in mates))
        base = played[sid].total(start)
        print(_show_seat("as played", played[sid], None, m, start))
        rec: dict[str, Any] = {"as played": base}
        for name in arms:
            print(_show_seat(name, runs[name][sid], base, m, start))
            rec[name] = runs[name][sid].total(start)
        if best:
            path, _ = best_path(m, sid, cheapest=cheapest, start=start, segment=segment)
            seat = replay(m, scripts={sid: path}, segment=segment, start=start, cheapest=cheapest)[sid]
            print(_show_seat("best path (foresight)", seat, base, m, start))
            print(f"      path per {segment} ticks from tick {start}: " + " ".join(str(x) for x in path))
            rec["best path"] = seat.total(start)
        out["stores"][sid] = rec
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="The pricing module against real match exports")
    ap.add_argument("what", choices=("rules", "recon", "rating", "replay", "engine", "following"))
    ap.add_argument("matches", nargs="+")
    ap.add_argument("--team", action="append", default=[], help="replay, rating: the team(s)")
    ap.add_argument("--arm", action="append", default=[], help="replay: name=JSON spec of an agent")
    ap.add_argument("--start", type=int, default=1, help="replay: first tick the policy decides (as recorded before)")
    ap.add_argument("--best", action="store_true", help="replay: also search the best path of each seat (slow)")
    ap.add_argument("--no-v3", action="store_true", help="replay: skip the enhanced_v3 arm")
    args = ap.parse_args()
    for directory in args.matches:
        m = load(directory)
        print(f"\n## {m.name}: {len(m.owner)} owned stores, {len(m.zones)} zones, suppliers {m.suppliers}, "
              f"reservation {m.reservation:.2f}, long-run unit cost {m.unit_cost:.2f}")
        if args.what == "rules":
            print("  ", check_rules(m))
        elif args.what == "engine":
            print("  ", check_replay(m))
        elif args.what == "recon":
            for key, value in score_reconstruction(m).items():
                print(f"   {key}: {value}")
        elif args.what == "following":
            for rec in following(m):
                print("   " + "  ".join(f"{k} {v}" for k, v in rec.items()))
        elif args.what == "rating":
            for rec in rating_table(m, extra=("Byte M3 Pro", "Byte M3 Pro 2", *args.team)):
                print(f"  {rec['team']:16s} score {rec['score']:9d}  stores {rec['stores']}  cash after auction "
                      f"{rec['start_cash']:6d}  customers at start {rec['start_customers']:4d}  unit cost (all in) "
                      f"{rec['unit_cost']:.2f}  earned per start customer {rec['score_per_start_customer']}  "
                      f"(at the list cost: {rec['gross_per_start_customer']})")
                for phase, v in rec.items():
                    if isinstance(v, dict):
                        print(f"      {phase:>8s}: price {v['price']}  zone {v['zone']}  units/t {v['units']}  "
                              f"served {v['served']}  customers vs start {v['share']}  rating {v['rating']}")
        else:
            arms: dict[str, Any] = {} if args.no_v3 else {"enhanced_v3": V3}
            for item in args.arm:
                name, _, spec = item.partition("=")
                arms[name] = json.loads(spec)
            for team in args.team:
                replay_team(m, team, arms, start=args.start, best=args.best)
    return 0


if __name__ == "__main__":
    sys.exit(main())
