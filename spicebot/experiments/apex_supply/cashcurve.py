"""Final score against the cash left after the auction, same stores (the supply side of the auction's
spending question).

    cd spicebot; PYTHONPATH=src python experiments/apex_supply/cashcurve.py \
        --arm v3='{"kind":"spicebot","strategy":"enhanced_v3"}' \
        --arm supply='{"kind":"spicebot","strategy":"apex_predator","modules":["supply"]}' \
        --cells arena20:sunday40:seq,strong19:generated:seq,openai2:sunday40:seq \
        --levels natural,5000,8000,15000,25000,40000,60000 --games 8 --seed supply-confirm-cash1 --workers 3

Every game is played by ``arena.supply_probe.play`` (the games of ``apex_bench`` with the same seed).
The auction is played normally; once it is over the focus team's cash is set to the level (``natural``
leaves it as the auction left it). The arms here differ only in the shop, so in one game every arm
and level holds the same stores. Results are cached per (arm, cell, seed, game, level) in ``--cache``.

Printed per cell and arm: score at each level and its paired ratio to the natural cash; profit per
tick in ticks 1-30 and 31-60 (score change, the leaders made 1,350-2,040 and 2,500-3,000); the
lowest cash and the ticks that ended with under 500; and the worth of one credit of starting cash
between consecutive levels (paired slope with its 95% interval).
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import os
import statistics
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path.cwd()))
from arena.apex_bench import FIELDS, SCENARIOS
from arena.core import merged_params
from arena.duel import FOCUS
from arena.fastsim import expand_roster
from arena.supply_probe import play

AUCTIONS = {"seq": "SEQUENTIAL", "par": "ZONE_PARALLEL"}
KEEP = ("rank", "final_score", "customers", "stores", "net_per_unit", "cheap_share", "min_cash", "min_cash_tick",
        "dry_ticks", "cash", "score", "durations", "rejected", "errors", "module_errors", "sold", "willing",
        "queue_cancel_loss", "lost_in_queue", "decision_ms_mean", "decision_ms_max")


def _key(spec: Any, cell: str, ticks: int, seed: str, index: int, level: Any) -> str:
    raw = json.dumps([spec, cell, ticks, seed, index, level, os.environ.get("CASH_TAG", "")], sort_keys=True)
    return hashlib.sha1(raw.encode()).hexdigest()


def _run(job: dict[str, Any]) -> dict[str, Any]:
    path = Path(job["path"])
    if path.is_file():
        return json.loads(path.read_text())
    try:
        rec = play(job["probe"])
    except Exception as exc:  # a broken game is reported, not fatal for the curve
        return {"error": repr(exc)}
    sheet = next(s for s in rec["sheets"] if s["team"] == FOCUS)
    out = {k: sheet[k] for k in KEEP if k in sheet}
    out["natural_cash"] = rec["natural_cash"]
    out["start_cash"] = rec["natural_cash"] if rec["cash_after"] is None else rec["cash_after"]
    tmp = path.with_suffix(f".tmp{os.getpid()}")
    tmp.write_text(json.dumps(out))
    tmp.rename(path)
    return out


def _ci(v: list[float]) -> tuple[float, float]:
    if not v:
        return float("nan"), float("nan")
    m = statistics.fmean(v)
    return m, (1.96 * statistics.stdev(v) / len(v) ** 0.5 if len(v) > 1 else float("nan"))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", action="append", required=True, help="name=spec (JSON)")
    ap.add_argument("--cells", required=True)
    ap.add_argument("--levels", default="natural,5000,8000,15000,25000,40000,60000")
    ap.add_argument("--games", type=int, default=8)
    ap.add_argument("--first", type=int, default=0)
    ap.add_argument("--ticks", type=int, default=500)
    ap.add_argument("--seed", default="supply-dev-cash")
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--cache", default=os.environ.get("CASH_CACHE", "cashcache"))
    ap.add_argument("--out", default=None, help="JSON with every game's numbers")
    args = ap.parse_args()
    arms = [(name, json.loads(spec)) for name, spec in (a.split("=", 1) for a in args.arm)]
    levels: list[int | None] = [None if x == "natural" else int(x) for x in args.levels.split(",")]
    cache = Path(args.cache)
    cache.mkdir(parents=True, exist_ok=True)
    cells = args.cells.split(",")
    jobs = []
    for cell in cells:
        base, _, scenario = cell.partition("@")
        field, game_map, auction = base.split(":")
        params = merged_params({"map": game_map, "playingTicks": args.ticks, "auctionStrategy": AUCTIONS[auction],
                                "announceLength": False, "auctionRoundDurationSeconds": 2,
                                **SCENARIOS.get(scenario, {})})
        for name, spec in arms:
            seats = expand_roster([{"kind": "spicebot", "label": FOCUS}, *FIELDS[field]])
            for s in seats:
                if s["entry"] == FOCUS:
                    s["spec"] = spec
            for i in range(args.first, args.first + args.games):
                for level in levels:
                    probe = {"index": i, "seed": f"{args.seed}/{cell}/{args.ticks}/g{i}", "seats": seats,
                             "params": params, "cash_after": level}
                    path = cache / (_key(spec, cell, args.ticks, args.seed, i, level) + ".json")
                    jobs.append({"cell": cell, "arm": name, "i": i, "level": level, "path": str(path), "probe": probe})
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        results = list(pool.map(_run, jobs, chunksize=1))
    table: dict[tuple[str, str, int, Any], dict[str, Any]] = {}
    for job, res in zip(jobs, results, strict=True):
        table[(job["cell"], job["arm"], job["i"], job["level"])] = res
    games = range(args.first, args.first + args.games)
    for cell in cells:
        for name, _ in arms:
            ok = [i for i in games if all("error" not in table[(cell, name, i, lv)] for lv in levels)]
            bad = len(games) - len(ok)
            nat = [table[(cell, name, i, None)]["natural_cash"] for i in ok] if None in levels else []
            print(f"\n{cell}  {name}  games {len(ok)}{f' ({bad} failed)' if bad else ''}"
                  + (f"  natural cash after the auction {statistics.fmean(nat):,.0f} "
                     f"(min {min(nat):,.0f}, max {max(nat):,.0f})" if nat else ""))
            print(f"  {'cash':>8s} {'score':>10s} {'vs natural':>15s} {'t1-30/tick':>10s} {'t31-60':>7s} "
                  f"{'t61-100':>7s} {'low cash':>8s} {'dry ticks':>9s} {'dry games':>9s} {'net/unit':>8s}")
            for lv in levels:
                rows = [table[(cell, name, i, lv)] for i in ok]
                if not rows:
                    continue
                score = statistics.fmean(r["final_score"] for r in rows)
                if None in levels and lv is not None:
                    ratio = _ci([table[(cell, name, i, lv)]["final_score"] / table[(cell, name, i, None)]["final_score"] - 1
                                 for i in ok])
                    vs = f"{100 * ratio[0]:+6.1f}% ± {100 * ratio[1]:4.1f}"
                else:
                    vs = ""
                p1 = statistics.fmean((r["score"]["30"] - r["start_cash"]) / 30 for r in rows)
                p2 = statistics.fmean((r["score"]["60"] - r["score"]["30"]) / 30 for r in rows)
                p3 = statistics.fmean((r["score"]["100"] - r["score"]["60"]) / 40 for r in rows)
                low = statistics.fmean(r["min_cash"] for r in rows)
                dry = statistics.fmean(r["dry_ticks"] for r in rows)
                dgames = sum(r["dry_ticks"] > 0 for r in rows)
                net = statistics.fmean(r["net_per_unit"] for r in rows)
                label = "natural" if lv is None else f"{lv:,}"
                print(f"  {label:>8s} {score:10,.0f} {vs:>15s} {p1:10,.0f} {p2:7,.0f} {p3:7,.0f} {low:8,.0f} "
                      f"{dry:9.1f} {dgames:4d}/{len(rows):<4d} {net:8.2f}")
            fixed = sorted(lv for lv in levels if lv is not None)

            def score_at(r: dict[str, Any], when: str) -> float:
                return float(r["final_score"] if when == "end" else r["score"][when])

            for when in ("end", "100", "200"):
                slopes = []
                for lo, hi in itertools.pairwise(fixed):
                    s = _ci([(score_at(table[(cell, name, i, hi)], when) - score_at(table[(cell, name, i, lo)], when))
                             / (hi - lo) for i in ok])
                    slopes.append(f"{lo // 1000}k-{hi // 1000}k {s[0]:5.2f} ± {s[1]:4.2f}")
                label = "final score" if when == "end" else f"score at tick {when}"
                print(f"  worth of a credit ({label} per credit of starting cash): " + "; ".join(slopes))
        if len(arms) > 1:
            a0 = arms[0][0]
            for name, _ in arms[1:]:
                parts = []
                for lv in levels:
                    ok = [i for i in games if "error" not in table[(cell, name, i, lv)] and "error" not in table[(cell, a0, i, lv)]]
                    r = _ci([table[(cell, name, i, lv)]["final_score"] / table[(cell, a0, i, lv)]["final_score"] - 1 for i in ok])
                    parts.append(f"{'natural' if lv is None else f'{lv // 1000}k'} {100 * r[0]:+.1f}% ± {100 * r[1]:.1f}")
                print(f"  {name} against {a0}, same cash: " + "; ".join(parts))
    if args.out:
        Path(args.out).write_text(json.dumps([{**{k: v for k, v in j.items() if k != "probe"}, "result": r}
                                              for j, r in zip(jobs, results, strict=True)], default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
