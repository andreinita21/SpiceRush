"""The benchmark every apex_predator change is measured on: paired duels over a fixed matrix.

    .venv/bin/python -m arena.apex_bench --b '{"kind":"spicebot","strategy":"apex_predator"}' --cells quick --games 20

Arm B (the candidate) against arm A (default: ``enhanced_v3``) in the focus seat of exactly the
same simulated games (arena/duel.py), one cell at a time. A cell is ``field:map:auction``:

* fields (arena/duel.py ``FIELDS``): ``arena20`` (the Opus and round-2 OpenAI bots with one
  enhanced_v2 and one enhanced_v3), ``openai2`` (the OpenAI field of E40/E41), ``pricewar19``
  (rivals that price low and fill the cheap suppliers, like the leaders of the practice games),
  ``strong19`` (strong rivals that do not fight over suppliers), ``v3copies5`` (five enhanced_v3),
  ``real20`` (clones of the 18 real teams of practice game 12; set name ``real``; 10 s rounds);
* maps: ``sunday40`` (the practice server's map), ``generated`` (the organizers' generator),
  ``default`` (24 stores for 20 teams: stores are scarce);
* auctions: ``seq`` (SEQUENTIAL) and ``par`` (ZONE_PARALLEL).

Games are 500 ticks unless ``--ticks`` says otherwise. Explore on one seed, confirm on another:
a result found and confirmed on the same games is not confirmed.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path
from typing import Any

from arena.core import VAR, dumps, merged_params
from arena.duel import FIELD_PARAMS, FIELDS, run, summarize

AUCTIONS = {"seq": "SEQUENTIAL", "par": "ZONE_PARALLEL"}
QUICK = ("arena20:sunday40:seq", "openai2:sunday40:seq", "pricewar19:sunday40:seq", "arena20:generated:par")
FULL = (
    "arena20:sunday40:seq", "arena20:generated:seq", "arena20:generated:par", "arena20:default:seq",
    "arena20:sunday40:par",
    "openai2:sunday40:seq", "openai2:generated:seq", "openai2:generated:par", "openai2:default:seq",
    "pricewar19:sunday40:seq", "pricewar19:generated:par",
    "strong19:sunday40:seq", "strong19:generated:seq", "strong19:generated:par", "strong19:default:seq",
    "v3copies5:sunday40:seq", "v3copies5:generated:par",
)
#: The field of the practice games, cloned from their logs (sim/opponents/realfield.py, docs/apex/realfield.md).
REAL = ("real20:sunday40:seq",)
SETS = {"quick": QUICK, "full": FULL, "real": REAL}


def _cells(arg: str) -> list[str]:
    out: list[str] = []
    for item in arg.split(","):
        out.extend(SETS.get(item, (item,)))
    for cell in out:
        field, game_map, auction = cell.split(":")
        if field not in FIELDS or game_map not in ("sunday40", "generated", "default") or auction not in AUCTIONS:
            raise SystemExit(f"celulă necunoscută: {cell}")
    return out


def _line(cell: str, s: dict[str, Any]) -> str:
    if not s.get("games"):
        return f"{cell:28s} niciun joc reușit ({s.get('failed', 0)} eșuate)"
    a, b, p = s["a"], s["b"], s["paired"]
    flags = ""
    for arm, r in (("A", a), ("B", b)):
        if r["dnq"] or r["errors"] or r["rejected"]:
            flags += f" {arm}: DNQ {100 * r['dnq']:.0f}% erori {r['errors']} respinse {r['rejected']}"
    return (f"{cell:28s} {s['games']:3d}  {a['rank']:5.2f} {b['rank']:5.2f}  {p['rank'][0]:+5.2f} ± {p['rank'][1]:4.2f}  "
            f"{100 * p['score_ratio'][0]:+6.1f}% ± {100 * p['score_ratio'][1]:4.1f}%  {p['b_better']:3d}/{p['a_better']:<3d} "
            f"{100 * a['win']:3.0f}%/{100 * b['win']:3.0f}%  {100 * a['top3']:3.0f}%/{100 * b['top3']:3.0f}%  "
            f"{a['customers']:4.0f}/{b['customers']:4.0f}  {100 * a['paid']:3.0f}%/{100 * b['paid']:3.0f}%{flags}")


HEADER = (f"{'celulă (teren:hartă:licitație)':28s} {'n':>3s}  {'locA':>5s} {'locB':>5s}  {'loc B−A':>12s}  "
          f"{'scor B/A':>15s}  {'B/A mai bun':>7s} {'loc 1 A/B':>9s}  {'top3 A/B':>9s}  {'clienți':>9s}  {'plătit':>9s}")


def main() -> int:
    ap = argparse.ArgumentParser(description="Matricea de dueluri pereche pentru apex_predator")
    ap.add_argument("--a", default='{"kind": "spicebot", "strategy": "enhanced_v3"}', help="brațul A (referința)")
    ap.add_argument("--b", required=True, help="brațul B (candidatul), ca spec de arenă (JSON)")
    ap.add_argument("--cells", default="quick", help="quick, full sau celule teren:hartă:licitație, separate prin virgulă")
    ap.add_argument("--games", type=int, default=20, help="jocuri pereche pe celulă")
    ap.add_argument("--ticks", type=int, default=500)
    ap.add_argument("--seed", default="apex-dev")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    a, b = json.loads(args.a), json.loads(args.b)
    report: dict[str, Any] = {"a": a, "b": b, "seed": args.seed, "ticks": args.ticks, "cells": {}}
    print(f"A = {dumps(a)}\nB = {dumps(b)}\n{HEADER}", flush=True)
    pooled_rank: list[float] = []
    pooled_score: list[float] = []
    started = time.time()
    for cell in _cells(args.cells):
        field, game_map, auction = cell.split(":")
        params = merged_params({"map": game_map, "playingTicks": args.ticks, "auctionStrategy": AUCTIONS[auction],
                                "announceLength": False, "auctionRoundDurationSeconds": 2,
                                **FIELD_PARAMS.get(field, {})})
        games = run(a, b, FIELDS[field], params, args.games, f"{args.seed}/{cell}/{args.ticks}", args.workers)
        summary = summarize(games)
        report["cells"][cell] = {"summary": summary, "games": games}
        print(_line(cell, summary), flush=True)
        for g in games:
            if "error" not in g["a"] and "error" not in g["b"] and g["a"]["score"]:
                pooled_rank.append(g["b"]["rank"] - g["a"]["rank"])
                pooled_score.append(g["b"]["score"] / g["a"]["score"] - 1)
    if len(pooled_rank) > 1:
        def ci(v: list[float]) -> str:
            return f"{statistics.fmean(v):+.3f} ± {1.96 * statistics.stdev(v) / len(v) ** 0.5:.3f}"
        print(f"toate celulele, {len(pooled_rank)} jocuri pereche: loc B−A {ci(pooled_rank)}; "
              f"scor B/A−1 {ci(pooled_score)}  ({time.time() - started:.0f} s)")
    out = Path(args.out) if args.out else VAR / "apex" / f"bench-{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(dumps(report), encoding="utf-8")
    print(f"detalii: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
