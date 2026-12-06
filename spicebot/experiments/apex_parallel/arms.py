"""Extra arms on the games of an ``arena.apex_bench`` run, without replaying the arms already played.

The games of apex_bench are fixed by (seed, cell, ticks, game index) and every arm of a game sees
the same map, seats and random numbers, so an arm played here on the same seed sits in exactly
the games of that report: its rows can be paired with arm A or B there game by game.

    PYTHONPATH=src:. python -m experiments.apex_parallel.arms --arm v4='{"kind":"spicebot","strategy":"enhanced_v4"}' \
        --cells arena20:generated:par --games 4 --seed parallel-confirm1 --workers 2 --out FILE
    python3 -I experiments/apex_parallel/arms.py --compare BENCH.json ARMS.json [ARMS.json ...]
    python3 -I experiments/apex_parallel/arms.py --table ARMS.json --ref v3 --vs par,v4
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from concurrent.futures import ProcessPoolExecutor
from typing import Any


def _one(job: dict[str, Any]) -> dict[str, Any]:
    from arena.duel import FOCUS
    from arena.fastsim import play_one

    seats = [dict(s) for s in job["seats"]]
    for s in seats:
        if s["entry"] == FOCUS:
            s["spec"] = job["spec"]
    rec = play_one({"index": job["index"], "series": job["index"], "seed": job["seed"], "map_seed": job["seed"],
                    "seats": seats, "params": job["params"]})
    if rec.get("error"):
        return {"cell": job["cell"], "arm": job["arm"], "index": job["index"], "error": rec["error"]}
    me = next(r for r in rec["rows"] if r["entry"] == FOCUS)
    row = {k: me[k] for k in ("rank", "score", "nw", "dnq", "stores", "paid", "customers", "rejected", "errors")}
    return {"cell": job["cell"], "arm": job["arm"], "index": job["index"], **row}


def play(arms: dict[str, dict[str, Any]], cells: list[str], games: int, seed: str, ticks: int,
         workers: int) -> list[dict[str, Any]]:
    from arena.apex_bench import AUCTIONS, FIELDS, SCENARIOS, _split
    from arena.core import base_settings, merged_params, validate_spec
    from arena.duel import FIELD_PARAMS, FOCUS
    from arena.fastsim import expand_roster

    strategy = dict(base_settings().strategy)
    jobs = []
    for cell in cells:
        field, game_map, auction, scenario = _split(cell)
        params = merged_params({"map": game_map, "playingTicks": ticks, "auctionStrategy": AUCTIONS[auction],
                                "announceLength": False, "auctionRoundDurationSeconds": 2,
                                **FIELD_PARAMS.get(field, {}), **SCENARIOS.get(scenario or "", {})})
        for spec in (*arms.values(), *FIELDS[field]):
            validate_spec(spec, strategy)
        seats = expand_roster([{"kind": "spicebot", "label": FOCUS}, *FIELDS[field]])
        cell_seed = f"{seed}/{cell}/{ticks}"
        for i in range(games):
            for arm, spec in arms.items():
                jobs.append({"cell": cell, "arm": arm, "spec": spec, "index": i, "seed": f"{cell_seed}/g{i}",
                             "seats": seats, "params": params})
    with ProcessPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(_one, jobs))


def ci(values: list[float]) -> str:
    if len(values) < 2:
        return f"{statistics.fmean(values):+.3f}" if values else "-"
    return f"{statistics.fmean(values):+.3f} ± {1.96 * statistics.stdev(values) / len(values) ** 0.5:.3f}"


def compare(bench: str, others: list[str]) -> None:
    """Every arm against arm A of the bench report, per cell and pooled."""
    with open(bench, encoding="utf-8") as fh:
        report = json.load(fh)
    rows: dict[tuple[str, int], dict[str, dict[str, Any]]] = {}
    for cell, entry in report["cells"].items():
        for g in entry["games"]:
            rows.setdefault((cell, g["index"]), {}).update({"A": g["a"], "B": g["b"]})
    for path in others:
        with open(path, encoding="utf-8") as fh:
            extra = json.load(fh)["rows"]
        for r in extra:
            rows.setdefault((r["cell"], r["index"]), {})[r["arm"]] = r
    arms = sorted({arm for v in rows.values() for arm in v} - {"A"}, key=lambda a: (a != "B", a))
    print(f"A = {json.dumps(report['a'])}; B = {json.dumps(report['b'])}; seed {report['seed']}")
    print(f"{'cell':28s} " + "  ".join(f"{arm + ': rank-A, score/A-1, cust, paid, DNQ':>44s}" for arm in arms))
    cells = list(dict.fromkeys(cell for cell, _ in rows))
    for cell in [*cells, "all"]:
        parts = []
        for arm in arms:
            games = [v for (c, _), v in rows.items() if (cell == "all" or c == cell) and "A" in v and arm in v
                     and "error" not in v["A"] and "error" not in v[arm] and v["A"]["score"]]
            if not games:
                parts.append(f"{'-':>44s}")
                continue
            rank = [g[arm]["rank"] - g["A"]["rank"] for g in games]
            score = [g[arm]["score"] / g["A"]["score"] - 1 for g in games]
            parts.append(f"{ci(rank):>14s} {ci(score):>15s} {statistics.fmean(g[arm]['customers'] for g in games):4.0f} "
                         f"{statistics.fmean(g[arm]['paid'] for g in games):4.2f} {sum(bool(g[arm]['dnq']) for g in games):2d}")
        print(f"{cell:28s} " + "  ".join(parts))


def table(path: str, ref: str, others: list[str]) -> None:
    """Arms of one arms file against the arm ``ref`` of the same file, per cell and pooled by map, field and all."""
    with open(path, encoding="utf-8") as fh:
        rows = json.load(fh)["rows"]
    games: dict[tuple[str, int], dict[str, dict[str, Any]]] = {}
    for r in rows:
        if "error" not in r:
            games.setdefault((r["cell"], r["index"]), {})[r["arm"]] = r
    cells = list(dict.fromkeys(cell for cell, _ in games))
    groups = [*cells, *sorted({"map " + c.split(":")[1] for c in cells}), *sorted({"field " + c.split(":")[0] for c in cells}), "all"]

    def member(cell: str, group: str) -> bool:
        if group == "all":
            return True
        if group.startswith("map "):
            return cell.split(":")[1] == group[4:]
        if group.startswith("field "):
            return cell.split(":")[0] == group[6:]
        return cell == group

    print(f"reference {ref}; per arm: rank - ref, score / ref - 1, better/worse, customers, paid, DNQ (ref DNQ)")
    for arm in others:
        print(f"== {arm}")
        for group in groups:
            gs = [v for (c, _), v in games.items() if member(c, group) and ref in v and arm in v and v[ref]["score"]]
            if not gs:
                continue
            rank = [g[arm]["rank"] - g[ref]["rank"] for g in gs]
            score = [g[arm]["score"] / g[ref]["score"] - 1 for g in gs]
            better = sum(g[arm]["rank"] < g[ref]["rank"] for g in gs)
            worse = sum(g[arm]["rank"] > g[ref]["rank"] for g in gs)
            print(f"  {group:30s} n {len(gs):3d}  rank {ci(rank):>15s}  score {ci(score):>15s}  {better:3d}/{worse:<3d} "
                  f"cust {statistics.fmean(g[ref]['customers'] for g in gs):4.0f}/{statistics.fmean(g[arm]['customers'] for g in gs):<4.0f} "
                  f"paid {statistics.fmean(g[ref]['paid'] for g in gs):4.2f}/{statistics.fmean(g[arm]['paid'] for g in gs):<4.2f} "
                  f"DNQ {sum(bool(g[arm]['dnq']) for g in gs)} ({sum(bool(g[ref]['dnq']) for g in gs)})")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--arm", action="append", default=[], help="name=SPEC (JSON)")
    ap.add_argument("--cells", default="")
    ap.add_argument("--games", type=int, default=4)
    ap.add_argument("--seed", default="parallel-dev")
    ap.add_argument("--ticks", type=int, default=500)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--out", default=None)
    ap.add_argument("--compare", nargs="+", default=None, help="BENCH.json ARMS.json ...")
    ap.add_argument("--table", default=None, help="ARMS.json: its arms against --ref")
    ap.add_argument("--ref", default="v3")
    ap.add_argument("--vs", default="", help="arms to compare with --ref, separated by commas")
    args = ap.parse_args()
    if args.table:
        table(args.table, args.ref, [a for a in args.vs.split(",") if a])
        return 0
    if args.compare:
        compare(args.compare[0], args.compare[1:])
        return 0
    arms = {name: json.loads(spec) for name, _, spec in (a.partition("=") for a in args.arm)}
    cells = [c for c in args.cells.split(",") if c]
    out = play(arms, cells, args.games, args.seed, args.ticks, args.workers)
    for r in out:
        if "error" in r:
            print(f"{r['cell']} {r['arm']} g{r['index']}: {r['error'].splitlines()[0]}")
    for cell in cells:
        for arm in arms:
            mine = [r for r in out if r["cell"] == cell and r["arm"] == arm and "error" not in r]
            if mine:
                print(f"{cell:30s} {arm:10s} n {len(mine)} rank {statistics.fmean(r['rank'] for r in mine):5.2f} "
                      f"score {statistics.fmean(r['score'] for r in mine):10.0f} cust {statistics.fmean(r['customers'] for r in mine):4.0f} "
                      f"paid {statistics.fmean(r['paid'] for r in mine):4.2f} stores {statistics.fmean(r['stores'] for r in mine):4.2f} "
                      f"DNQ {sum(bool(r['dnq']) for r in mine)}", flush=True)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            json.dump({"arms": arms, "seed": args.seed, "ticks": args.ticks, "rows": out}, fh)
    return 0


if __name__ == "__main__":
    sys.exit(main())
