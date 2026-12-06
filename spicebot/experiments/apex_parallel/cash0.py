"""What a credit of cash at tick 0 is worth to the focus seat: the same game played again with
its balance set to a chosen amount when the auction ends (same stores, same rivals, same seed).

One line per cell and amount: the profit made in the game (score minus the amount it started
with) and, against the amount below it, what each extra credit of starting cash was worth
(1 = its face value: the profit did not change).

    PYTHONPATH=src python -m experiments.apex_parallel.cash0 --cells strong19:generated:par \
        --games 12 --levels 2000,10000,30000,60000,100000
"""

from __future__ import annotations

import argparse
import json
import statistics
from typing import Any

from experiments.apex_parallel.lab import FOCUS, full_game, jobs_for, run

import spicebot.sim.game as sim_game

_run_auction = sim_game.run_auction


def with_cash(job: dict[str, Any]) -> dict[str, Any]:
    """`full_game`, with the focus seat's balance set to ``job['cash0']`` when the auction ends."""
    team = next(s["team"] for s in job["seats"] if s["entry"] == FOCUS)

    def run_auction(world: Any, *args: Any, **kwargs: Any) -> Any:
        result = _run_auction(world, *args, **kwargs)
        world.balance[team] = job["cash0"]
        return result

    sim_game.run_auction = run_auction
    try:
        rec = full_game(job)
    finally:
        sim_game.run_auction = _run_auction
    row = next(r for r in rec["rows"] if r["entry"] == FOCUS)
    return {"index": job["index"], "cash0": job["cash0"], "score": row["score"], "rank": row["rank"],
            "customers": row["customers"], "stores": row["stores"], "dnq": row["dnq"]}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--cells", default="strong19:generated:par")
    ap.add_argument("--games", type=int, default=12)
    ap.add_argument("--levels", default="2000,10000,30000,60000,100000")
    ap.add_argument("--seed", default="parallel-dev")
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--ticks", type=int, default=500)
    ap.add_argument("--focus", default='{"kind":"spicebot","strategy":"enhanced_v3"}')
    args = ap.parse_args()
    levels = [int(x) for x in args.levels.split(",")]
    focus = json.loads(args.focus)
    for cell in args.cells.split(","):
        field, game_map, auction = cell.split(":")
        strategy = "ZONE_PARALLEL" if auction == "par" else "SEQUENTIAL"
        base = jobs_for(field, game_map, strategy, args.games, f"{args.seed}/{cell}/{args.ticks}", focus, ticks=args.ticks)
        jobs = [{**job, "cash0": level} for job in base for level in levels]
        recs = [r for r in run(jobs, args.workers, with_cash) if not r["dnq"]]
        by = {level: {r["index"]: r for r in recs if r["cash0"] == level} for level in levels}
        print(f"{cell} ({args.ticks} ticks, {args.games} games): customers {statistics.fmean(r['customers'] for r in recs):.0f}")
        previous = None
        for level in levels:
            rows = by[level]
            profit = statistics.fmean(r["score"] - level for r in rows.values())
            line = f"  cash at tick 0 {level:7d}: profit {profit:10.0f}  rank {statistics.fmean(r['rank'] for r in rows.values()):5.2f}"
            if previous is not None:
                both = sorted(set(rows) & set(by[previous]))
                per = [1.0 + ((rows[i]["score"] - level) - (by[previous][i]["score"] - previous)) / (level - previous) for i in both]
                half = 1.96 * statistics.stdev(per) / len(per) ** 0.5 if len(per) > 1 else 0.0
                line += f"  one more credit above {previous} was worth {statistics.fmean(per):5.2f} +- {half:.2f}"
            print(line, flush=True)
            previous = level
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
