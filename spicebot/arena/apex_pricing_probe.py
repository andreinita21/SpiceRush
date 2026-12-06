"""Per-tick truth of simulated games, for the pricing module of apex_predator (docs/apex/pricing.md).

    .venv/bin/python -m arena.apex_pricing_probe --b '{"kind":"spicebot","strategy":"apex_predator"}' \
        --cell pricewar19:sunday40:seq --games 4 --seed pricing-dev --table

The duel (arena/duel.py) says who scored more; this says why. It plays the same games as
``arena.apex_bench`` does for the same seed and cell (game ``i`` here is game ``i`` there), once per
arm, and records what the rules engine did to every store on every tick: price, willing demand,
sales, stock, rating and each zone's sales-weighted average price. Nothing in the simulator is
changed: the engine's ``World`` is wrapped by a subclass that writes down each tick's report.

Printed per arm: the focus team's rating path, its share of its zones' customers against the start,
its price against the zone average, and its profit per customer and tick by phase of the game. With
``--table`` also the store-by-store table of the real-match analyses (battles/*/analysis_E43.md).
The focus agent may publish what it believed (``agent.pricing_trace``: tick -> store id -> dict);
the probe then scores those beliefs against the truth (``--beliefs``).
"""

from __future__ import annotations

import argparse
import json
import random
import statistics
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import spicebot.sim.game as sim_game
from arena.apex_bench import AUCTIONS, FIELDS, SCENARIOS, _split
from arena.core import base_settings, build_agent, dumps, game_params, make_map, merged_params
from arena.duel import FOCUS
from arena.fastsim import expand_roster
from spicebot.core.model import AuctionRules
from spicebot.rules.engine import Limits, TickReport, World
from spicebot.rules.formulas import allocate_stock, demand_fraction, jround
from spicebot.runtime.state import beliefs_from
from spicebot.sim.auction import SEQUENTIAL, ZONE_PARALLEL
from spicebot.sim.game import GameConfig, run_game

#: Ticks shown in the store tables (the marks of the real-match analyses).
MARKS = (2, 5, 10, 20, 35, 50, 75, 100, 150, 200, 250, 300, 350, 400, 450, 499)


class RecordingWorld(World):
    """The rules engine, unchanged, keeping every tick's outcome per store and per zone."""

    log: list[dict[str, Any]]
    paid: dict[str, int]
    refunded: dict[str, int]

    def submit_contract(self, team: str, *args: Any, **kwargs: Any) -> Any:
        contract = super().submit_contract(team, *args, **kwargs)
        if not hasattr(self, "paid"):
            self.paid, self.refunded = {}, {}
        self.paid[team] = self.paid.get(team, 0) + contract.price * contract.qty * contract.duration
        return contract

    def cancel_contract(self, team: str, contract_id: int) -> int:
        refund = super().cancel_contract(team, contract_id)
        if not hasattr(self, "paid"):
            self.paid, self.refunded = {}, {}
        self.refunded[team] = self.refunded.get(team, 0) + refund
        return refund

    def step(self) -> TickReport:
        if not hasattr(self, "log"):
            self.log = []
        if not hasattr(self, "paid"):
            self.paid, self.refunded = {}, {}
        prices = {s.id: s.price for s in self.stores.values() if s.owner is not None}
        scores = None
        report = super().step()
        k, mean = self.params.demand_elasticity_k, self.wholesale_mean
        stores: dict[int, dict[str, Any]] = {}
        zone_units: dict[int, float] = {}
        zone_value: dict[int, float] = {}
        zone_sellers: dict[int, int] = {}
        served: dict[int, list[int]] = {}
        for z in self.zones:
            for sid in z.store_ids:
                if self.stores[sid].owner is not None:
                    served.setdefault(sid, []).append(z.id)
        for sid, st in report.stores.items():
            store = self.stores[sid]
            if store.owner is None or sid not in prices:
                continue
            price = prices[sid] or 0
            fraction = demand_fraction(price, k, mean)
            demand = [min(jround(pool * fraction), pool) for pool in st.pools]
            stock_at_shopping = (store.stock or 0) + st.sold
            takes = allocate_stock(stock_at_shopping, demand) if store.stock is not None else [0] * len(demand)
            for zone_id, take in zip(sorted(served.get(sid, [])), takes, strict=False):
                if take > 0:
                    zone_units[zone_id] = zone_units.get(zone_id, 0.0) + take
                    zone_value[zone_id] = zone_value.get(zone_id, 0.0) + take * price
                    zone_sellers[zone_id] = zone_sellers.get(zone_id, 0) + 1
            stores[sid] = {
                "price": price, "willing": st.willing, "sold": st.sold, "stock": store.stock or 0,
                "rating": store.rating, "customers": sum(st.customers), "delivered": st.delivered,
                "wasted": st.wasted, "fd": st.fulfillment_delta, "pd": st.price_delta,
                "zone_sold": dict(zip(sorted(served.get(sid, [])), takes, strict=False)),
            }
        averages = {z: zone_value[z] / zone_units[z] for z in zone_units if zone_units[z] > 0}
        if self.tick % 10 == 0 or self.finished:
            scores = {t: self.score(t) for t in self.balance}
        focus = {
            "balance": self.balance.get(FOCUS, 0), "score": self.score(FOCUS) if FOCUS in self.balance else 0,
            "paid": self.paid.get(FOCUS, 0), "refunded": self.refunded.get(FOCUS, 0),
            "contracts": sum(self.refund_value(c) for c in self.contracts.values() if c.team == FOCUS and c.live),
        }
        self.log.append({"tick": self.tick, "stores": stores, "zone_avg": averages, "zone_sellers": zone_sellers,
                         "scores": scores, "focus": focus})
        return report


def play(job: dict[str, Any]) -> dict[str, Any]:
    """One game with the focus seat played by ``job["spec"]``; the whole trace comes back."""
    sim_game.World = RecordingWorld  # type: ignore[misc]
    captured: list[RecordingWorld] = []
    original_init = RecordingWorld.__init__

    def init(self: RecordingWorld, *a: Any, **kw: Any) -> None:
        original_init(self, *a, **kw)
        captured.append(self)

    RecordingWorld.__init__ = init  # type: ignore[method-assign]
    try:
        settings = base_settings()
        p = merged_params(job["params"])
        seats = [dict(s) for s in job["seats"]]
        for s in seats:
            if s["entry"] == FOCUS:
                s["spec"] = job["spec"]
        seed = job["seed"]
        rng = random.Random(f"{seed}/seats")
        order = list(range(len(seats)))
        rng.shuffle(order)
        game_map = make_map(p, len(seats), seed)
        sim = settings.simulation
        rules = AuctionRules(int(p["startingBalance"]), int(p["auctionRoundDurationSeconds"]),
                             int(p["auctionPollIntervalMs"]), int(p["auctionBidCooldownMs"]),
                             int(p["auctionMaxStoresPerTeam"]), sim.min_bid, sim.max_bid)
        truth = game_params(p)
        believed = beliefs_from(settings.overrides, settings.priors)
        config = GameConfig(
            params=truth, playing_ticks=int(p["playingTicks"]), rules=rules,
            auction_strategy=ZONE_PARALLEL if p["auctionStrategy"] == "ZONE_PARALLEL" else SEQUENTIAL,
            reveal_game_length=bool(p["announceLength"]),
            limits=Limits(sim.max_live_contracts, sim.max_total_contracts),
            beliefs=believed, membership_known=True,
        )
        strategy = dict(settings.strategy)
        agents = {}
        entry_of = {}
        for idx in order:
            seat = seats[idx]
            agents[seat["team"]] = build_agent(seat["spec"], strategy, random.Random(f"{seed}/agent/{idx}"))
            entry_of[seat["team"]] = seat["entry"]
        started = time.perf_counter()
        result = run_game(game_map, agents, config, random.Random(f"{seed}/game"), track=(FOCUS,))
        world = captured[-1]
        focus = result.teams[FOCUS]
        return {
            "seed": seed, "index": job["index"], "ticks": world.tick, "budget": int(p["startingBalance"]),
            "log": world.log,
            "zones": {z.id: {"population": z.population, "stores": list(z.store_ids)} for z in world.zones},
            "owner": {s.id: s.owner for s in world.stores.values()},
            "entry": entry_of,
            "focus": {"rank": focus.rank, "score": focus.score, "paid": focus.paid_at_auction,
                      "customers": focus.customers, "stores": focus.stores, "errors": focus.agent_errors,
                      "rejected": focus.rejected_actions,
                      "ms_mean": focus.decision_ms_total / max(1, focus.decisions), "ms_max": focus.decision_ms_max},
            "scores": {t: r.score for t, r in result.teams.items()},
            "ranks": {t: r.rank for t, r in result.teams.items()},
            "reservation": truth.demand_elasticity_k * sum(s.price for s in game_map.suppliers) / len(game_map.suppliers),
            "trace": getattr(agents[FOCUS], "pricing_trace", None),
            "wall_s": round(time.perf_counter() - started, 1),
        }
    finally:
        RecordingWorld.__init__ = original_init  # type: ignore[method-assign]


# --------------------------------------------------------------------------- what the trace says


def store_zones(game: dict[str, Any]) -> dict[int, list[int]]:
    out: dict[int, list[int]] = {}
    for zid, z in game["zones"].items():
        for sid in z["stores"]:
            if game["owner"].get(sid) is not None:
                out.setdefault(sid, []).append(zid)
    return out


def mechanism(game: dict[str, Any], phases: tuple[tuple[int, int], ...]) -> dict[str, Any]:
    """The focus team's numbers by phase: rating, share of customers against the start, price
    against the zone average (sales-weighted over its zones), profit per customer and tick."""
    mine = [sid for sid, o in game["owner"].items() if o == FOCUS]
    log = game["log"]
    start_customers = game["focus"]["customers"] or 1.0
    score_at = {0: game["budget"] - game["focus"]["paid"]}
    for row in log:
        if row["scores"] is not None:
            score_at[row["tick"]] = row["scores"][FOCUS]
    out: dict[str, Any] = {"phases": {}}
    for lo, hi in phases:
        rows = [r for r in log if lo < r["tick"] <= hi]
        if not rows:
            continue
        units = revenue = 0.0
        avg_num = avg_den = 0.0
        cust = 0.0
        rating_end = []
        short = 0
        delivered = wasted = 0
        for r in rows:
            for sid in mine:
                st = r["stores"].get(sid)
                if st is None:
                    continue
                units += st["sold"]
                delivered += st["delivered"]
                wasted += st["wasted"]
                revenue += st["sold"] * st["price"]
                cust += st["customers"]
                short += st["willing"] > 0 and st["sold"] < 0.8 * st["willing"]
                for zid, sold in st["zone_sold"].items():
                    if sold > 0 and zid in r["zone_avg"] and r["zone_sellers"].get(zid, 0) >= 2:
                        avg_num += sold * r["zone_avg"][zid]
                        avg_den += sold
        last = rows[-1]
        for sid in mine:
            if sid in last["stores"]:
                rating_end.append(last["stores"][sid]["rating"])
        a = max((t for t in score_at if t <= lo), default=0)
        b = max((t for t in score_at if t <= hi), default=0)
        ticks = max(1, b - a)
        before = next((r["focus"] for r in log if r["tick"] == lo), {"paid": 0, "refunded": 0, "contracts": 0})
        after = rows[-1]["focus"]
        # Goods paid for in the phase, net of refunds and of what is still owed back on live contracts.
        supply = ((after["paid"] - after["refunded"] - after["contracts"])
                  - (before["paid"] - before["refunded"] - before["contracts"]))
        out["phases"][f"{lo}-{hi}"] = {
            "price": revenue / units if units else 0.0,
            "zone_avg": avg_num / avg_den if avg_den else 0.0,
            "units_per_tick": units / len(rows),
            "customers": cust / len(rows),
            "share_vs_start": cust / len(rows) / start_customers,
            "rating_end": statistics.fmean(rating_end) if rating_end else 0.0,
            "profit_per_customer_tick": (score_at[b] - score_at[a]) / ticks / start_customers,
            "short_store_ticks": short,
            "cost_per_delivered": supply / delivered if delivered else 0.0,
            "delivered_per_tick": delivered / len(rows),
            "wasted_per_tick": wasted / len(rows),
        }
    return out


def table(game: dict[str, Any]) -> str:
    """The store-by-store table of the real-match analyses, from the simulator's truth."""
    zones_of = store_zones(game)
    mine = sorted(sid for sid, o in game["owner"].items() if o == FOCUS)
    by_tick = {r["tick"]: r for r in game["log"]}
    lines = []
    for sid in mine:
        zs = zones_of.get(sid, [])
        rivals = sorted({s for z in zs for s in game["zones"][z]["stores"] if game["owner"].get(s) and s != sid})
        lines.append(f"\n=== store {sid} (focus), zones {zs} pop {[game['zones'][z]['population'] for z in zs]}")
        lines.append("tick | us: price rating sold/willing stock  zoneavg |" + "".join(
            f" {str(game['entry'].get(game['owner'][s], game['owner'][s]))[:14]:14s}#{s:02d} |" for s in rivals))
        for t in MARKS:
            r = by_tick.get(t)
            if r is None or sid not in r["stores"]:
                continue
            st = r["stores"][sid]
            avgs = "/".join(f"{r['zone_avg'].get(z, 0):.1f}" for z in zs)
            line = f"{t:4d} | {st['price']:5d} {st['rating']:5.2f} {st['sold']:4d}/{st['willing']:4d} {st['stock']:4d}  {avgs:>9s} |"
            for s in rivals:
                q = r["stores"].get(s)
                line += f"  {q['price']:5d}/{q['rating']:4.2f}/{q['sold']:4d} |" if q else "      -/   -/   - |"
            lines.append(line)
    return "\n".join(lines)


def belief_errors(game: dict[str, Any]) -> dict[str, Any] | None:
    """How far the focus agent's published beliefs were from the truth (zone averages, rival prices)."""
    trace = game.get("trace")
    if not trace:
        return None
    by_tick = {r["tick"]: r for r in game["log"]}
    avg_err: list[float] = []
    exact = total = 0
    rival_err: list[float] = []
    rival_exact = rival_total = 0
    for tick, per_zone in trace.get("zone_avg", {}).items():
        row = by_tick.get(int(tick))
        if row is None:
            continue
        for zid, believed in per_zone.items():
            truth = row["zone_avg"].get(int(zid))
            if truth is None or believed is None or row["zone_sellers"].get(int(zid), 0) < 2:
                continue
            avg_err.append(abs(believed - truth))
            total += 1
            exact += abs(believed - truth) < 0.05
    for tick, per_store in trace.get("rival_price", {}).items():
        row = by_tick.get(int(tick))
        if row is None:
            continue
        for sid, believed in per_store.items():
            st = row["stores"].get(int(sid))
            if st is None or believed is None or st["sold"] <= 0:
                continue
            rival_err.append(abs(believed - st["price"]))
            rival_total += 1
            rival_exact += abs(believed - st["price"]) < 0.5
    out: dict[str, Any] = {}
    if avg_err:
        avg_err.sort()
        out["zone_avg"] = {"n": total, "within_0.05": exact / total, "mean_abs": statistics.fmean(avg_err),
                           "p90": avg_err[int(0.9 * (len(avg_err) - 1))]}
    if rival_err:
        rival_err.sort()
        out["rival_price"] = {"n": rival_total, "exact": rival_exact / rival_total,
                              "mean_abs": statistics.fmean(rival_err), "p90": rival_err[int(0.9 * (len(rival_err) - 1))]}
    return out or None


def _fmt_phase(name: str, ph: dict[str, Any]) -> str:
    return (f"    {name:>8s}: price {ph['price']:5.1f}  zone avg {ph['zone_avg']:5.1f}  ({100 * (ph['price'] / ph['zone_avg'] - 1) if ph['zone_avg'] else 0:+5.1f}%)"
            f"  units/t {ph['units_per_tick']:6.1f}  share vs start {ph['share_vs_start']:5.3f}  rating at end {ph['rating_end']:4.2f}"
            f"  profit/cust/tick {ph['profit_per_customer_tick']:5.2f}  short {ph['short_store_ticks']:.0f}"
            f"  cost/delivered {ph['cost_per_delivered']:5.2f}  delivered/t {ph['delivered_per_tick']:6.1f}  wasted/t {ph['wasted_per_tick']:4.1f}")


def main() -> int:
    ap = argparse.ArgumentParser(description="Per-tick truth of simulated games for the pricing module")
    ap.add_argument("--a", default='{"kind": "spicebot", "strategy": "enhanced_v3"}')
    ap.add_argument("--b", default=None, help="second arm (optional)")
    ap.add_argument("--cell", default="pricewar19:sunday40:seq")
    ap.add_argument("--ticks", type=int, default=500)
    ap.add_argument("--games", type=int, default=3)
    ap.add_argument("--first", type=int, default=0, help="index of the first game")
    ap.add_argument("--seed", default="pricing-dev")
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--param", action="append", default=[], help="another game parameter, key=value (JSON)")
    ap.add_argument("--table", action="store_true", help="print the store tables")
    ap.add_argument("--beliefs", action="store_true", help="score the focus agent's published beliefs")
    ap.add_argument("--dump", default=None, help="write every trace to this JSON file")
    args = ap.parse_args()
    field, game_map, auction, scenario = _split(args.cell)
    extra = {k: json.loads(v) for k, v in (item.split("=", 1) for item in args.param)}
    params = merged_params({"map": game_map, "playingTicks": args.ticks, "auctionStrategy": AUCTIONS[auction],
                            "announceLength": False, "auctionRoundDurationSeconds": 2, **extra,
                            **SCENARIOS.get(scenario or "", {})})
    seats = expand_roster([{"kind": "spicebot", "label": FOCUS}, *FIELDS[field]])
    arms = [("A", json.loads(args.a))] + ([("B", json.loads(args.b))] if args.b else [])
    length = int(params["playingTicks"])
    third = length // 5
    phases = ((0, third), (third, 3 * third), (3 * third, length))
    jobs = []
    for i in range(args.first, args.first + args.games):
        for arm, spec in arms:
            jobs.append({"index": i, "arm": arm, "seed": f"{args.seed}/{args.cell}/{args.ticks}/g{i}", "seats": seats,
                         "params": params, "spec": spec})
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        games = list(pool.map(play, jobs))
    pooled: dict[str, dict[str, list[float]]] = {arm: {} for arm, _ in arms}
    for job, game in zip(jobs, games, strict=True):
        f = game["focus"]
        print(f"\n## game {job['index']} arm {job['arm']}: rank {f['rank']} score {f['score']} paid {f['paid']} "
              f"customers {f['customers']:.0f} stores {f['stores']} errors {f['errors']} rejected {f['rejected']} "
              f"decision ms mean {f['ms_mean']:.1f} max {f['ms_max']:.0f}  ({game['wall_s']} s)")
        m = mechanism(game, phases)
        for name, ph in m["phases"].items():
            print(_fmt_phase(name, ph))
            for key, value in ph.items():
                pooled[job["arm"]].setdefault(f"{name}:{key}", []).append(value)
        pooled[job["arm"]].setdefault("score", []).append(f["score"])
        pooled[job["arm"]].setdefault("rank", []).append(f["rank"])
        if args.beliefs:
            print(f"    beliefs: {belief_errors(game)}")
        if args.table:
            print(table(game))
    print("\n## means over the games")
    for arm, _ in arms:
        d = pooled[arm]
        print(f"  arm {arm}: score {statistics.fmean(d['score']):.0f} rank {statistics.fmean(d['rank']):.2f}")
        for lo, hi in phases:
            name = f"{lo}-{hi}"
            if f"{name}:price" not in d:
                continue
            print(_fmt_phase(name, {k.split(":", 1)[1]: statistics.fmean(v) for k, v in d.items() if k.startswith(name + ":")}))
    if args.dump:
        out = Path(args.dump)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(dumps({"args": vars(args), "games": [{**g, "arm": j["arm"]} for j, g in zip(jobs, games, strict=True)]}),
                       encoding="utf-8")
        print(f"traces: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
