"""Whole games of one cell with every team's row kept: who ends where, with what portfolio.

    PYTHONPATH=src python -m experiments.apex_parallel.league --cells arena20:generated:par --games 20 --seed parallel-dev

The games are those of arena.apex_bench for the same seed and cell (focus seat = ``--focus``).
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from collections import defaultdict
from typing import Any

from arena.apex_bench import AUCTIONS, FIELDS, SCENARIOS, _split
from arena.core import merged_params
from arena.duel import FOCUS
from arena.fastsim import expand_roster
from experiments.apex_parallel.lab import full_game, run


def cell_jobs(cell: str, games: int, seed: str, focus: dict[str, Any], ticks: int = 500) -> list[dict[str, Any]]:
    field, game_map, auction, scenario = _split(cell)
    params = merged_params({"map": game_map, "playingTicks": ticks, "auctionStrategy": AUCTIONS[auction],
                            "announceLength": False, "auctionRoundDurationSeconds": 2,
                            **SCENARIOS.get(scenario or "", {})})
    seats = expand_roster([{"kind": "spicebot", "label": FOCUS}, *FIELDS[field]])
    base = f"{seed}/{cell}/{ticks}"
    return [{"index": i, "seed": f"{base}/g{i}", "map_seed": f"{base}/g{i}", "seats": seats, "params": params,
             "focus": focus} for i in range(games)]


def table(recs: list[dict[str, Any]]) -> str:
    by: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for rec in recs:
        for row in rec["rows"]:
            by[row["entry"]].append(row)
    lines = [f"{'entry':28s} {'n':>3s} {'rank':>5s} {'score':>9s} {'cust':>5s} {'paid':>6s} {'stores':>6s} {'DNQ':>4s} {'score/cust':>10s}"]
    for entry, rows in sorted(by.items(), key=lambda kv: statistics.fmean(r["rank"] for r in kv[1])):
        cust = statistics.fmean(r["customers"] for r in rows)
        score = statistics.fmean(r["score"] for r in rows)
        lines.append(f"{entry:28s} {len(rows):3d} {statistics.fmean(r['rank'] for r in rows):5.2f} {score:9.0f} {cust:5.0f} "
                     f"{statistics.fmean(r['paid'] for r in rows):6.0f} {statistics.fmean(r['stores'] for r in rows):6.2f} "
                     f"{sum(r['dnq'] for r in rows):4d} {score / cust if cust else 0:10.0f}")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--focus", default='{"kind": "spicebot", "strategy": "enhanced_v3"}')
    ap.add_argument("--cells", required=True)
    ap.add_argument("--games", type=int, default=20)
    ap.add_argument("--ticks", type=int, default=500)
    ap.add_argument("--seed", default="parallel-dev")
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--out", default=None, help="directory for one JSON per cell")
    args = ap.parse_args()
    for cell in args.cells.split(","):
        started = time.time()
        recs = run(cell_jobs(cell, args.games, args.seed, json.loads(args.focus), args.ticks), args.workers, full_game)
        print(f"== {cell}: {len(recs)} games, {time.time() - started:.0f} s\n{table(recs)}", flush=True)
        if args.out:
            with open(f"{args.out}/{cell.replace(':', '_')}.json", "w", encoding="utf-8") as fh:
                json.dump(recs, fh)
    return 0


if __name__ == "__main__":
    sys.exit(main())
