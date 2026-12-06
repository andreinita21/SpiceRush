"""Trace single games of an arena.apex_series run (fresh focus object), tick by tick.

usage: PYTHONPATH=src:. python trace_series_game.py SEED CELL SERIES ROUND [SERIES ROUND ...]
"""
from __future__ import annotations

import json
import sys

import arena.fastsim as fastsim
from arena import apex_trace
from arena.apex_bench import AUCTIONS, FIELDS, SCENARIOS, _split
from arena.core import merged_params
from arena.duel import FOCUS
from spicebot.rules import engine
from spicebot.rules.engine import World


def main() -> None:
    seed, cell = sys.argv[1], sys.argv[2]
    pairs = [(int(sys.argv[i]), int(sys.argv[i + 1])) for i in range(3, len(sys.argv), 2)]
    field, game_map, auction, scenario = _split(cell)
    params = merged_params({"map": game_map, "playingTicks": 500, "auctionStrategy": AUCTIONS[auction],
                            "announceLength": False, "auctionRoundDurationSeconds": 2, **SCENARIOS.get(scenario or "", {})})
    seats = fastsim.expand_roster([{"kind": "spicebot", "label": FOCUS}, *FIELDS[field]])
    for s in seats:
        if s["entry"] == FOCUS:
            s["spec"] = {"kind": "opponent", "name": "gpt62_apex_v2"}
    for i, r in pairs:
        tracer = apex_trace.Tracer(FOCUS)
        original = World.step

        def step(self: World, tracer=tracer, original=original) -> engine.TickReport:
            pre = tracer.before(self)
            report = original(self)
            tracer.after(self, report, pre)
            return report

        World.step = step
        try:
            rec = fastsim.play_one({"index": r, "series": i, "seed": f"{seed}/{cell}/s{i}/r{r}", "map_seed": f"{seed}/{cell}/s{i}",
                                    "seats": [dict(s) for s in seats], "params": params})
        finally:
            World.step = original
        me = next(row for row in rec["rows"] if row["entry"] == FOCUS)
        rows = tracer.rows
        print(f"== {cell} series {i} round {r + 1}: rank {me['rank']} score {me['score']} paid {me['paid']:.3f} stores {me['stores']} "
              f"rejected {me['rejected']} errors {me['errors']}", flush=True)
        print("   tick    score     cash live que units ord can  stock  sold  want  spend refund  asked        rating")
        last = 0
        for row in rows:
            t = row["tick"]
            if t in (1, 2, 3, 4, 5, 6, 8, 10, 15, 20, 25, 30, 40, 50, 60, 70, 80, 90, 100, 110, 120, 130, 140, 150, 175, 200, 250, 300, 350, 400, 450, 500):
                seg = rows[last:t]
                print(f"   {t:4d} {row['score']:8d} {row['balance']:8d} {row['live']:4d} {row['queued']:3d} {row['active_units']:5d} "
                      f"{sum(x['orders'] for x in seg):3d} {sum(x['cancels'] for x in seg):3d} {row['stock']:6d} {row['sold']:5d} {row['willing']:5d} "
                      f"{sum(x['spend'] for x in seg):6d} {sum(x['refunds'] for x in seg):6d}  {row['asked']!s:12s} {row['rating']:.2f}")
                last = t
        idle = [x["tick"] for x in rows if x["live"] == 0 and x["orders"] == 0]
        empty = [x["tick"] for x in rows if x["stock"] == 0 and x["sold"] == 0]
        print(f"   ticks with no contract and no order: {len(idle)} (first {idle[:1]}, last {idle[-1:]}); ticks with nothing on any shelf and no sale: {len(empty)} (first {empty[:1]}, last {empty[-1:]})")
        json.dump(rows, open(f"/tmp/claude-1000/s/884759033213/scratchpad/out/trace_{cell.replace(':', '_')}_s{i}_r{r}.json", "w"))


main()
