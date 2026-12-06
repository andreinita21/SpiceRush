"""Auction-only comparison of candidate settings of the focus seat over several fields.

One line per field and candidate: what the focus seat ended the auction with (customers at the
starting ratings, cash paid, stores, games without a store) and how it bought (sealed or early
bids, how many of each won), next to the best rival entry. Fast for fields without the Opus bots.

    PYTHONPATH=src python -m experiments.apex_parallel.quick --fields openai2,strong19 --games 40 \
        --set '{}' --set '{"parallel_plan": false}'
"""

from __future__ import annotations

import argparse
import json
import statistics
import time
from collections import defaultdict
from typing import Any

from experiments.apex_parallel.lab import auction_only, jobs_for, run

#: Credits one customer earns over a 500-tick game with the documented settings (docs/apex/parallel.md).
CUSTOMER_VALUE = 5000.0


def summary(recs: list[dict[str, Any]]) -> dict[str, float]:
    out: dict[str, list[float]] = defaultdict(list)
    for rec in recs:
        focus = next(t for t, row in rec["teams"].items() if row["entry"] == "Focus")
        row = rec["teams"][focus]
        out["customers"].append(row["customers"])
        out["paid"].append(row["paid"])
        out["stores"].append(row["stores"])
        out["none"].append(1.0 if row["stores"] == 0 else 0.0)
        out["errors"].append(row["errors"])
        out["worth"].append(row["customers"] * CUSTOMER_VALUE - row["paid"])
        rivals: dict[str, list[float]] = defaultdict(list)
        for t, other in rec["teams"].items():
            if t != focus:
                rivals[other["entry"]].append(other["customers"] * CUSTOMER_VALUE - other["paid"])
        out["best_rival"].append(max(statistics.fmean(v) for v in rivals.values()))
        out["beaten"].append(
            statistics.fmean(
                1.0 if row["customers"] * CUSTOMER_VALUE - row["paid"] > o["customers"] * CUSTOMER_VALUE - o["paid"] else 0.0
                for t, o in rec["teams"].items()
                if t != focus
            )
        )
        mine = [b for b in rec["log"] if b["team"] == focus]
        out["early"].append(sum(1 for b in mine if not b["final"]))
        out["final"].append(sum(1 for b in mine if b["final"]))
        won = [r for r in rec["rounds"] if r["winner"] == focus]
        out["fallback"].append(sum(1 for r in won if r["outcome"] == "FALLBACK"))
        out["wall"].append(rec["wall_s"])
    return {k: statistics.fmean(v) for k, v in out.items()} | {"n": float(len(recs)), "each": out["worth"]}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--fields", default="openai2,strong19,pricewar19,v3copies5")
    ap.add_argument("--map", default="generated")
    ap.add_argument("--games", type=int, default=40)
    ap.add_argument("--seed", default="parallel-dev")
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--strategy", default="apex_predator")
    ap.add_argument("--round-seconds", type=int, default=2)
    ap.add_argument("--set", action="append", default=[], help="JSON of settings for one candidate (repeatable)")
    ap.add_argument("--extra", default="{}", help="JSON of game parameters laid over the cell's")
    ap.add_argument("--out", default=None, help="directory for the records of every run")
    args = ap.parse_args()
    candidates = [json.loads(s) for s in args.set] or [{}]
    extra = {"auctionRoundDurationSeconds": args.round_seconds, **json.loads(args.extra)}
    print(
        f"{'field':12s} {'candidate':44s} {'cust':>5s} {'paid':>6s} {'stores':>6s} {'none':>4s} {'worth':>8s} "
        f"{'rival':>8s} {'beats':>5s} {'early':>5s} {'final':>5s} {'fallb':>5s} {'err':>3s} {'s':>4s}  worth against the first candidate"
    )
    for field in args.fields.split(","):
        cell = f"{field}:{args.map}:par"
        first: list[float] | None = None
        for setting in candidates:
            focus = {"kind": "spicebot", "strategy": args.strategy, "set": setting}
            jobs = jobs_for(field, args.map, "ZONE_PARALLEL", args.games, f"{args.seed}/{cell}/500", focus, extra=extra)
            started = time.time()
            recs = run(jobs, args.workers, auction_only)
            s = summary(recs)
            label = json.dumps(setting, separators=(",", ":"))[:44]
            against = ""
            if first is None:
                first = s["each"]
            else:  # the same games, so the difference is taken game by game
                diff = [b - a for a, b in zip(first, s["each"], strict=True)]
                half = 1.96 * statistics.stdev(diff) / len(diff) ** 0.5 if len(diff) > 1 else 0.0
                better = sum(1 for d in diff if d > 0)
                against = f"  {statistics.fmean(diff):+9.0f} +- {half:6.0f} (better {better}, worse {sum(1 for d in diff if d < 0)})"
            print(
                f"{field:12s} {label:44s} {s['customers']:5.0f} {s['paid']:6.0f} {s['stores']:6.2f} "
                f"{s['none'] * s['n']:4.0f} {s['worth']:8.0f} {s['best_rival']:8.0f} {s['beaten']:5.2f} "
                f"{s['early']:5.1f} {s['final']:5.1f} {s['fallback']:5.2f} {s['errors'] * s['n']:3.0f} "
                f"{time.time() - started:4.0f}{against}",
                flush=True,
            )
            if args.out:
                name = f"{args.out}/{field}-{args.map}-{abs(hash(json.dumps(setting, sort_keys=True))) % 10**8}.json"
                with open(name, "w", encoding="utf-8") as fh:
                    json.dump({"setting": setting, "recs": recs}, fh)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
