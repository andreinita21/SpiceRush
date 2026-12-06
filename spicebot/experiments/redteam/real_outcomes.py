# ruff: noqa  (one-off analysis of a practice-match export: python3 -I real_outcomes.py <export dir> [team names])
import csv, sys, json
from collections import Counter
from pathlib import Path
for d in sys.argv[1:]:
    root = Path(d)
    rr = list(csv.DictReader(open(root / "db/auction_rounds.csv", newline="", encoding="utf-8")))
    print(root.name, "rounds", len(rr), "columns", list(rr[0].keys()))
    for k in rr[0]:
        vals = Counter(r[k] for r in rr)
        if len(vals) <= 8:
            print("   ", k, dict(vals))
    w = json.load(open(root / "world.json", encoding="utf-8"))
    def walk(o, path=""):
        if isinstance(o, dict):
            for k, v in o.items():
                if isinstance(v, (dict, list)):
                    walk(v, path + "/" + k)
                elif any(s in k.lower() for s in ("auction", "strategy", "round", "bid", "budget", "balance", "tick", "duration", "cooldown")):
                    print("    world", path + "/" + k, "=", v)
        elif isinstance(o, list) and o and isinstance(o[0], dict) and len(path) < 30:
            walk(o[0], path + "[0]")
    walk(w)
