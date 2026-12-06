"""Paired duels with a per-arm cache: the same games as arena.duel / arena.apex_bench (same seeds),
but an arm that has already played a game is not played again.

    python -m bench --b '<spec>' --cells c1,c2 --games 20 --seed auction-dev [--a '<spec>'] [--ticks 500]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import statistics
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

from arena.apex_bench import FIELDS, SCENARIOS, SETS
from arena.core import merged_params
from arena.duel import FOCUS
from arena.fastsim import expand_roster, play_one

AUCTIONS = {"seq": "SEQUENTIAL", "par": "ZONE_PARALLEL"}
CACHE = Path(os.environ.get("BENCH_CACHE", str(Path(__file__).resolve().parent / "cache")))
EXTRA_FIELDS: dict[str, list[dict[str, Any]]] = {}


def _key(spec: dict, cell: str, ticks: int, seed: str, index: int, extra: dict) -> str:
    raw = json.dumps([spec, cell, ticks, seed, index, extra, os.environ.get("BENCH_TAG", "")], sort_keys=True)
    return hashlib.sha1(raw.encode()).hexdigest()


def _arm(job: dict[str, Any]) -> dict[str, Any]:
    path = CACHE / (job["key"] + ".json")
    if path.is_file():
        return json.loads(path.read_text())
    seats = [dict(s) for s in job["seats"]]
    for s in seats:
        if s["entry"] == FOCUS:
            s["spec"] = job["spec"]
    burn = int(job["spec"].get("burn", 0)) if isinstance(job["spec"], dict) else 0
    if burn:
        import spicebot.sim.game as game_module
        original = game_module.run_auction

        def patched(world, agents, *args, **kwargs):
            result = original(world, agents, *args, **kwargs)
            team = next(seat["team"] for seat in seats if seat["entry"] == FOCUS)
            world.balance[team] = max(0, world.balance[team] + burn)
            return result
        game_module.run_auction = patched
    try:
        rec = play_one({"index": job["index"], "series": job["index"], "seed": job["seed"], "map_seed": job["seed"],
                        "seats": seats, "params": job["params"]})
    finally:
        if burn:
            game_module.run_auction = original
    if rec.get("error"):
        return {"error": rec["error"]}
    me = next(r for r in rec["rows"] if r["entry"] == FOCUS)
    out = {k: me[k] for k in ("rank", "score", "nw", "dnq", "stores", "paid", "customers", "rejected", "errors")}
    others = [r for r in rec["rows"] if r["entry"] != FOCUS]
    out["best_other"] = max((r["score"] for r in others), default=0)
    out["field"] = [(r["entry"], r["rank"], r["score"], round(r["paid"], 4), round(r["customers"], 1), r["stores"]) for r in rec["rows"]]
    out["wall_s"] = rec["wall_s"]
    CACHE.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp%d" % os.getpid())
    tmp.write_text(json.dumps(out))
    tmp.rename(path)
    return out


def _ci(v: list[float]) -> tuple[float, float]:
    if not v:
        return 0.0, float("nan")
    return statistics.fmean(v), (1.96 * statistics.stdev(v) / len(v) ** 0.5 if len(v) > 1 else float("nan"))


def fields() -> dict[str, list[dict[str, Any]]]:
    return {**FIELDS, **EXTRA_FIELDS}


def run_cell(a: dict, b: dict, cell: str, games: int, seed: str, ticks: int, workers: int, extra: dict | None = None,
             first: int = 0) -> list[dict[str, Any]]:
    base, _, scenario = cell.partition("@")
    field, game_map, auction = base.split(":")
    extra = extra or {}
    params = merged_params({"map": game_map, "playingTicks": ticks, "auctionStrategy": AUCTIONS[auction],
                            "announceLength": False, "auctionRoundDurationSeconds": 2, **extra,
                            **SCENARIOS.get(scenario, {})})
    seats = expand_roster([{"kind": "spicebot", "label": FOCUS}, *fields()[field]])
    jobs = []
    for i in range(first, first + games):
        gseed = f"{seed}/{cell}/{ticks}/g{i}"
        for spec in (a, b):
            jobs.append({"index": i, "seed": gseed, "seats": seats, "params": params, "spec": spec,
                         "key": _key(spec, cell, ticks, seed, i, extra)})
    unique = list({j["key"]: j for j in jobs}.values())
    with ProcessPoolExecutor(max_workers=workers) as pool:
        done = dict(zip([j["key"] for j in unique], pool.map(_arm, unique)))
    res = [done[j["key"]] for j in jobs]
    return [{"index": first + i, "a": res[2 * i], "b": res[2 * i + 1]} for i in range(games)]


def summarize(games: list[dict[str, Any]]) -> dict[str, Any]:
    ok = [g for g in games if "error" not in g["a"] and "error" not in g["b"]]
    out: dict[str, Any] = {"games": len(ok), "failed": len(games) - len(ok)}
    if not ok:
        return out
    for arm in ("a", "b"):
        rows = [g[arm] for g in ok]
        n = len(rows)
        out[arm] = {"win": sum(r["rank"] == 1 for r in rows) / n, "top3": sum(r["rank"] <= 3 for r in rows) / n,
                    "top7": sum(r["rank"] <= 7 for r in rows) / n, "dnq": sum(bool(r["dnq"]) for r in rows) / n,
                    "rank": statistics.fmean(r["rank"] for r in rows), "score": statistics.fmean(r["score"] for r in rows),
                    "paid": statistics.fmean(r["paid"] for r in rows),
                    "customers": statistics.fmean(r["customers"] for r in rows),
                    "stores": statistics.fmean(r["stores"] for r in rows),
                    "rejected": sum(r["rejected"] for r in rows), "errors": sum(r["errors"] for r in rows)}
    out["paired"] = {"rank": _ci([g["b"]["rank"] - g["a"]["rank"] for g in ok]),
                     "score_ratio": _ci([g["b"]["score"] / g["a"]["score"] - 1 for g in ok if g["a"]["score"]]),
                     "customers": _ci([g["b"]["customers"] - g["a"]["customers"] for g in ok]),
                     "b_better": sum(g["b"]["score"] > g["a"]["score"] for g in ok),
                     "a_better": sum(g["b"]["score"] < g["a"]["score"] for g in ok)}
    return out


def line(cell: str, s: dict[str, Any]) -> str:
    if not s.get("games"):
        return f"{cell:28s} no game ({s.get('failed', 0)} failed)"
    a, b, p = s["a"], s["b"], s["paired"]
    flags = ""
    for arm, r in (("A", a), ("B", b)):
        if r["dnq"] or r["errors"] or r["rejected"]:
            flags += f" {arm}: DNQ {100 * r['dnq']:.0f}% err {r['errors']} rej {r['rejected']}"
    return (f"{cell:28s} {s['games']:3d}  {a['rank']:5.2f} {b['rank']:5.2f}  {p['rank'][0]:+5.2f} ± {p['rank'][1]:4.2f}  "
            f"{100 * p['score_ratio'][0]:+6.1f}% ± {100 * p['score_ratio'][1]:4.1f}%  {p['b_better']:3d}/{p['a_better']:<3d} "
            f"{100 * a['win']:3.0f}%/{100 * b['win']:3.0f}%  {100 * a['top3']:3.0f}%/{100 * b['top3']:3.0f}%  "
            f"{a['customers']:4.0f}/{b['customers']:4.0f}  {100 * a['paid']:3.0f}%/{100 * b['paid']:3.0f}%  "
            f"{a['stores']:.2f}/{b['stores']:.2f}{flags}")


HEADER = (f"{'cell':28s} {'n':>3s}  {'rkA':>5s} {'rkB':>5s}  {'rank B-A':>12s}  {'score B/A':>15s}  {'B/A better':>7s} "
          f"{'win A/B':>9s}  {'top3 A/B':>9s}  {'cust A/B':>9s}  {'paid A/B':>9s}  stores")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", default='{"kind": "spicebot", "strategy": "enhanced_v3"}')
    ap.add_argument("--b", required=True)
    ap.add_argument("--cells", required=True)
    ap.add_argument("--games", type=int, default=20)
    ap.add_argument("--first", type=int, default=0)
    ap.add_argument("--ticks", type=int, default=500)
    ap.add_argument("--seed", default="auction-dev")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--param", action="append", default=[])
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()
    a, b = json.loads(args.a), json.loads(args.b)
    extra = {k: json.loads(v) for k, v in (item.split("=", 1) for item in args.param)}
    if not args.quiet:
        print(f"A = {json.dumps(a)}\nB = {json.dumps(b)}\nseed {args.seed} ticks {args.ticks} {extra or ''}\n{HEADER}", flush=True)
    pooled_rank: list[float] = []
    pooled_score: list[float] = []
    t0 = time.time()
    cells = [c for item in args.cells.split(",") for c in SETS.get(item, (item,))]
    for cell in cells:
        games = run_cell(a, b, cell, args.games, args.seed, args.ticks, args.workers, extra, args.first)
        print(line(cell, summarize(games)), flush=True)
        for g in games:
            if "error" in g["a"] or "error" in g["b"]:
                print("ERROR", str(g["a"].get("error"))[:80], str(g["b"].get("error"))[:160].replace("\n", " "))
                continue
            if g["a"]["score"]:
                pooled_rank.append(g["b"]["rank"] - g["a"]["rank"])
                pooled_score.append(g["b"]["score"] / g["a"]["score"] - 1)
    if len(pooled_rank) > 1:
        r, s = _ci(pooled_rank), _ci(pooled_score)
        print(f"all cells, {len(pooled_rank)} paired games: rank B-A {r[0]:+.3f} ± {r[1]:.3f}; score B/A-1 {100 * s[0]:+.2f}% ± {100 * s[1]:.2f}%  ({time.time() - t0:.0f} s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
