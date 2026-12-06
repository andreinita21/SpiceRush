# ruff: noqa  (one-off red-team script; run from spicebot/ with PYTHONPATH=src:.)
import sys, time, json
from arena.fastsim import expand_roster, play_one
from spicebot.sim.opponents.hostile import OPPONENTS

def roster(extra=()):
    r = [{"kind": "spicebot", "strategy": "enhanced_v3", "label": "Focus"}]
    for cls in OPPONENTS:
        r.append({"kind": "opponent", "name": cls.name, "label": cls.name})
    r.append({"kind": "opponent", "name": "hostile_denier", "label": "hostile_denier #2"})
    for name in ("kelly_bidder", "shark", "price_warrior", "supply_baron", "monopolist", "claude_plan", *extra):
        r.append({"kind": "opponent", "name": name, "label": name})
    return r

maps = sys.argv[1].split(",") if len(sys.argv) > 1 else ["generated", "default", "sunday40"]
ticks = int(sys.argv[2]) if len(sys.argv) > 2 else 30
for m in maps:
    for auction in ("SEQUENTIAL", "ZONE_PARALLEL"):
        t = time.time()
        rec = play_one({"index": 0, "series": 0, "seed": f"smoke/{m}/{auction}", "map_seed": f"smoke/{m}",
                        "seats": expand_roster(roster()), "params": {"map": m, "playingTicks": ticks, "auctionStrategy": auction}})
        if rec["error"]:
            print(m, auction, "ERROR", rec["error"]); continue
        bad = [(r["team"], r["rejected"], r["errors"]) for r in rec["rows"] if r["rejected"] or r["errors"]]
        print(f"{m:10s} {auction:14s} {time.time()-t:5.1f}s bad={bad}")
        print("   ", " | ".join(f"{r['team'][:16]}:{r['rank']}/{r['stores']}s/{r['score']//1000}k" for r in rec["rows"]))
