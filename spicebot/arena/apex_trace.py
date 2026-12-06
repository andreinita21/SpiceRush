"""What two strategies do differently, decision by decision, on the same simulated games.

    .venv/bin/python -m arena.apex_trace --b '{"kind":"opponent","name":"gpt62_apex_v2"}' \
        --cells arena20:sunday40:seq,openai2:sunday40:seq --games 12 --seed postmortem-dev --workers 2

Arm A (default ``enhanced_v3``) and arm B play the focus seat of exactly the same games, as in
``arena/duel.py``. ``duel`` says who wins; this says why. The focus seat is followed through the
rules engine tick by tick, and each game is reduced to what explains a score:

* the auction: stores, cash paid, customers bought (the stores' customers on the first tick) and
  the price of one customer;
* supply: contracts signed and cancelled, how long they are, the list price of the suppliers used,
  the premium offered over it, the net cost of a unit that reached the shelf, units wasted on a
  full shelf, cash lost in supplier queues;
* selling, by phase of the game: the price charged and how it compares with the rivals in the same
  zones, the rating, customers, the share of the demand that was served, and the profit per
  customer and tick (the growth of the score over the phase divided by the customers served).

The game itself is played by ``arena.fastsim.play_one``, unchanged: the trace only reads the world
before and after each step, and the traced score is checked against the game's own result.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import arena.fastsim as fastsim
from arena.apex_bench import AUCTIONS, FIELDS
from arena.core import VAR, base_settings, dumps, merged_params, validate_spec
from arena.duel import FOCUS
from spicebot.rules import engine
from spicebot.rules.engine import ACTIVE, CANCELLED, QUEUED, World

#: Phases of a game, as (name, first tick, last tick) for a 500-tick game; scaled for other lengths.
PHASES = (("start 1-30", 1, 30), ("growth 31-150", 31, 150), ("middle 151-400", 151, 400), ("end 401-500", 401, 500))


class Tracer:
    """Follows one team through ``World.step``."""

    def __init__(self, team: str) -> None:
        self.team = team
        self.rows: list[dict[str, Any]] = []
        self.orders: list[tuple[int, int, int, int, int, int]] = []  # tick, list price, offer, qty, duration, supplier
        self.cancelled: list[tuple[int, bool]] = []  # tick, was still queued
        self._live: dict[int, str] = {}  # contract id -> status after the previous step
        self._balance: int | None = None
        self.cheapest = 0
        self.end_refunds = 0  # refund value of the contracts still live when the game ends

    def before(self, world: World) -> dict[str, Any]:
        team = self.team
        mine = [c for c in world.contracts.values() if c.team == team]
        new = [c for c in mine if c.submitted_tick == world.tick and c.id not in self._live and c.status != CANCELLED]
        spend = 0
        for c in new:
            self.orders.append((world.tick, world.suppliers[c.supplier_id].price, c.price, c.qty, c.duration, c.supplier_id))
            spend += c.price * c.qty * c.duration
        cancels = 0
        for cid, status in self._live.items():
            c = world.contracts[cid]
            if c.status == CANCELLED:
                cancels += 1
                self.cancelled.append((world.tick, status == QUEUED))
        stores = world.stores_of(team)
        rivals: list[float] = []
        for s in stores:
            seen = set()
            for z in world.zones:
                if s.id in z.store_ids:
                    for sid in z.store_ids:
                        o = world.stores[sid]
                        if o.owner not in (None, team) and o.price and (o.stock or 0) > 0 and sid not in seen:
                            seen.add(sid)
                            rivals.append(float(o.price))
        return {"spend": spend, "orders": len(new), "cancels": cancels,
                "prices": {s.id: s.price for s in stores}, "rival_price": statistics.fmean(rivals) if rivals else None,
                "balance_before": world.balance[team] + spend if self._balance is None else self._balance}

    def after(self, world: World, report: engine.TickReport, pre: dict[str, Any]) -> None:
        team = self.team
        stores = world.stores_of(team)
        st = [report.stores.get(s.id) for s in stores]
        revenue = sum(x.revenue for x in st if x)
        balance = world.balance[team]
        refunds = balance - pre["balance_before"] - revenue + pre["spend"]
        self._balance = balance
        live = [c for c in world.contracts.values() if c.team == team and c.live]
        self._live = {c.id: c.status for c in live}
        self.cheapest = world.cheapest_supplier_price
        self.end_refunds = sum(world.refund_value(c) for c in live)
        sold = sum(x.sold for x in st if x)
        self.rows.append({
            "tick": world.tick, "score": world.score(team), "balance": balance,
            "customers": sum(sum(x.customers) for x in st if x), "willing": sum(x.willing for x in st if x),
            "sold": sold, "revenue": revenue, "delivered": sum(x.delivered for x in st if x),
            "wasted": sum(x.wasted for x in st if x), "stock": sum((s.stock or 0) for s in stores),
            "rating": statistics.fmean(s.rating for s in stores) if stores else 0.0,
            "price": (revenue / sold) if sold else None, "asked": [pre["prices"].get(s.id) for s in stores],
            "rival_price": pre["rival_price"], "spend": pre["spend"], "refunds": refunds, "orders": pre["orders"],
            "cancels": pre["cancels"], "live": len(live), "queued": sum(1 for c in live if c.status == QUEUED),
            "active_units": sum(c.qty for c in live if c.status == ACTIVE),
            "d_price": sum(x.price_delta for x in st if x), "d_fulfil": sum(x.fulfillment_delta for x in st if x),
        })


def _traced_game(job: dict[str, Any]) -> dict[str, Any]:
    """One game with the focus seat traced, in a worker process."""
    tracer = Tracer(FOCUS)
    original = World.step

    def step(self: World) -> engine.TickReport:
        pre = tracer.before(self)
        report = original(self)
        tracer.after(self, report, pre)
        return report

    World.step = step  # type: ignore[method-assign]
    try:
        rec = fastsim.play_one(job)
    finally:
        World.step = original  # type: ignore[method-assign]
    if rec.get("error"):
        return {"error": rec["error"]}
    me = next(r for r in rec["rows"] if r["entry"] == FOCUS)
    rows = tracer.rows
    if rows and rows[-1]["score"] != me["score"]:
        return {"error": f"trace disagrees with the game: {rows[-1]['score']} != {me['score']}"}
    return {"row": me, "trace": reduce(tracer, me, job["budget"])}


def _mean(values: list[float]) -> float | None:
    values = [v for v in values if v is not None]
    return statistics.fmean(values) if values else None


def reduce(tr: Tracer, me: dict[str, Any], budget: int) -> dict[str, Any]:
    """One traced game as the numbers that explain its score."""
    rows = tr.rows
    cheapest = tr.cheapest
    n = len(rows)
    paid = round(me["paid"] * budget)
    start = budget - paid
    first = rows[0] if rows else {}
    spend = sum(r["spend"] for r in rows)
    refunds = sum(r["refunds"] for r in rows)
    delivered = sum(r["delivered"] for r in rows)
    wasted = sum(r["wasted"] for r in rows)
    sold = sum(r["sold"] for r in rows)
    revenue = sum(r["revenue"] for r in rows)
    end = rows[-1] if rows else {"score": start, "balance": start, "stock": 0}
    net_supply = spend - refunds - tr.end_refunds  # cash that stayed with the suppliers
    units = sum(o[3] * o[4] for o in tr.orders)
    out: dict[str, Any] = {
        "rank": me["rank"], "score": me["score"], "stores": me["stores"], "paid": paid,
        "customers_bought": first.get("customers", 0),
        "price_per_customer": paid / first["customers"] if first.get("customers") else None,
        "fair_share": me["customers"],  # population split evenly among the owned stores of each zone
        "cash_after_auction": start,
        "operating_profit": end["score"] - start,
        "contracts": len(tr.orders), "cancels": len(tr.cancelled), "cancels_queued": sum(1 for c in tr.cancelled if c[1]),
        "duration_mean": _mean([float(o[4]) for o in tr.orders]),
        "duration_units": sum(o[3] * o[4] * o[4] for o in tr.orders) / units if units else None,
        "list_price_ordered": sum(o[1] * o[3] * o[4] for o in tr.orders) / units if units else None,
        "premium_ordered": sum((o[2] - o[1]) * o[3] * o[4] for o in tr.orders) / units if units else None,
        "share_cheapest": sum(o[3] * o[4] for o in tr.orders if o[1] == cheapest) / units if units else None,
        "unit_cost_delivered": net_supply / delivered if delivered else None,
        "unit_cost_sold": (net_supply - end["stock"] * cheapest) / sold if sold else None,
        "waste_share": wasted / (delivered + wasted) if delivered + wasted else None,
        "price_mean": revenue / sold if sold else None,
        "units_sold": sold, "revenue": revenue,
        "fulfilment": sold / max(1, sum(r["willing"] for r in rows)),
        "customer_ticks": sum(r["customers"] for r in rows),
        "customers_last": end.get("customers", 0),
        "rating_last": end.get("rating"),
        "peak_live": max((r["live"] for r in rows), default=0),
        "idle_ticks": sum(1 for r in rows if r["live"] == 0 and r["orders"] == 0),
        "empty_ticks": sum(1 for r in rows if r["stock"] == 0 and r["sold"] < r["willing"]),
        "first_sale_tick": next((r["tick"] for r in rows if r["sold"] > 0), None),
        "phases": {},
    }
    prev_score = start
    for name, lo, hi in PHASES:
        lo, hi = max(1, round(lo * n / 500)), min(n, round(hi * n / 500))
        part = [r for r in rows if lo <= r["tick"] <= hi]
        if not part:
            continue
        cust = sum(r["customers"] for r in part)
        p_sold = sum(r["sold"] for r in part)
        p_rev = sum(r["revenue"] for r in part)
        gain = part[-1]["score"] - prev_score
        prev_score = part[-1]["score"]
        rel = [r["price"] / r["rival_price"] for r in part if r["price"] and r["rival_price"]]
        out["phases"][name] = {
            "profit": gain, "profit_per_customer_tick": gain / cust if cust else None,
            "customers": cust / len(part), "price": p_rev / p_sold if p_sold else None,
            "price_vs_rivals": statistics.fmean(rel) if rel else None,
            "rating_end": part[-1]["rating"], "fulfilment": p_sold / max(1, sum(r["willing"] for r in part)),
            "units_per_customer": p_sold / cust if cust else None,
            "d_rating_price": sum(r["d_price"] for r in part), "d_rating_fulfil": sum(r["d_fulfil"] for r in part),
            "spend": sum(r["spend"] for r in part), "cancels": sum(r["cancels"] for r in part),
            "wasted": sum(r["wasted"] for r in part),
        }
    out["path"] = {k: [r[k] for r in rows if r["tick"] in (1, 5, 10, 20, 30, 50, 75, 100, 150, 200, 300, 400, 450, 500)]
                   for k in ("tick", "score", "balance", "customers", "sold", "willing", "stock", "rating", "price",
                             "rival_price", "live", "queued", "active_units")}
    return out


def _pair(job: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {"index": job["index"], "seed": job["seed"]}
    for arm in ("a", "b"):
        seats = [dict(s) for s in job["seats"]]
        for s in seats:
            if s["entry"] == FOCUS:
                s["spec"] = job[arm]
        out[arm] = _traced_game({"index": job["index"], "series": job["index"], "seed": job["seed"],
                                 "map_seed": job["seed"], "seats": seats, "params": job["params"],
                                 "budget": job["budget"]})
    return out


def _ci(values: list[float]) -> str:
    if len(values) < 2:
        return "n/a"
    return f"{statistics.fmean(values):+.3g} ± {1.96 * statistics.stdev(values) / len(values) ** 0.5:.2g}"


def _fmt(v: float | None) -> str:
    if v is None:
        return "-"
    if abs(v) >= 1000:
        return f"{v:,.0f}"
    return f"{v:.3f}" if abs(v) < 10 else f"{v:.1f}"


TOP = ("rank", "score", "stores", "paid", "customers_bought", "price_per_customer", "cash_after_auction",
       "operating_profit", "customer_ticks", "customers_last", "rating_last", "price_mean", "fulfilment",
       "units_sold", "unit_cost_delivered", "unit_cost_sold", "list_price_ordered", "premium_ordered",
       "share_cheapest", "contracts", "cancels", "cancels_queued", "duration_mean", "duration_units",
       "waste_share", "peak_live", "idle_ticks", "empty_ticks", "first_sale_tick")
PHASE_KEYS = ("profit", "profit_per_customer_tick", "customers", "price", "price_vs_rivals", "rating_end",
              "fulfilment", "units_per_customer", "d_rating_price", "d_rating_fulfil", "spend", "cancels", "wasted")


def table(games: list[dict[str, Any]]) -> str:
    ok = [g for g in games if "error" not in g["a"] and "error" not in g["b"]]
    lines = [f"  {len(ok)} paired games" + (f", {len(games) - len(ok)} failed" if len(ok) != len(games) else "")]
    if not ok:
        for g in games:
            for arm in ("a", "b"):
                if "error" in g[arm]:
                    lines.append("   " + g[arm]["error"].splitlines()[0])
        return "\n".join(lines)
    lines.append(f"  {'':28s} {'A':>12s} {'B':>12s}   B - A (paired, 95%)")

    def row(label: str, get: Any) -> None:
        a = [get(g["a"]["trace"]) for g in ok]
        b = [get(g["b"]["trace"]) for g in ok]
        both = [(x, y) for x, y in zip(a, b, strict=True) if x is not None and y is not None]
        lines.append(f"  {label:28s} {_fmt(_mean(a)):>12s} {_fmt(_mean(b)):>12s}   "
                     f"{_ci([y - x for x, y in both]) if both else 'n/a'}")

    for key in TOP:
        row(key, lambda t, k=key: t[k])
    for name, _, _ in PHASES:
        lines.append(f"  -- {name}")
        for key in PHASE_KEYS:
            row("   " + key, lambda t, n=name, k=key: (t["phases"].get(n) or {}).get(k))
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="Paired, traced games of two strategies in the focus seat")
    ap.add_argument("--a", default='{"kind": "spicebot", "strategy": "enhanced_v3"}')
    ap.add_argument("--b", required=True)
    ap.add_argument("--cells", default="arena20:sunday40:seq,openai2:sunday40:seq", help="field:map:auction, comma-separated")
    ap.add_argument("--games", type=int, default=12)
    ap.add_argument("--ticks", type=int, default=500)
    ap.add_argument("--seed", default="trace-dev")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    a, b = json.loads(args.a), json.loads(args.b)
    strategy = dict(base_settings().strategy)
    report: dict[str, Any] = {"a": a, "b": b, "seed": args.seed, "ticks": args.ticks, "cells": {}}
    print(f"A = {dumps(a)}\nB = {dumps(b)}", flush=True)
    started = time.time()
    for cell in args.cells.split(","):
        field, game_map, auction = cell.split(":")
        for spec in (a, b, *FIELDS[field]):
            validate_spec(spec, strategy)
        params = merged_params({"map": game_map, "playingTicks": args.ticks, "auctionStrategy": AUCTIONS[auction],
                                "announceLength": False, "auctionRoundDurationSeconds": 2})
        seats = fastsim.expand_roster([{"kind": "spicebot", "label": FOCUS}, *FIELDS[field]])
        # the same games as arena.apex_bench plays for this seed and cell
        jobs = [{"index": i, "seed": f"{args.seed}/{cell}/{args.ticks}/g{i}", "seats": seats, "params": params,
                 "a": a, "b": b, "budget": int(params["startingBalance"])} for i in range(args.games)]
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            games = list(pool.map(_pair, jobs))
        report["cells"][cell] = games
        print(f"\n{cell}\n{table(games)}", flush=True)
    out = Path(args.out) if args.out else VAR / "apex" / f"trace-{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(dumps(report), encoding="utf-8")
    print(f"\n({time.time() - started:.0f} s) details: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
