# ruff: noqa  (one-off analysis script: python3 -I zone_story.py <unpacked match export> "<team>" [tick,tick,...])
"""A team's stores against the stores they share zones with, over the game: rating, price and
units sold at chosen ticks. Shows how customers move inside a zone as ratings drift apart."""
import csv, sys, collections
D = sys.argv[1]; TEAM = sys.argv[2]
TICKS = [int(x) for x in sys.argv[3].split(",")] if len(sys.argv) > 3 else [10, 25, 50, 100, 150, 200, 300, 400, 499]
def rows(name):
    with open(f"{D}/{name}", newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))
zs = collections.defaultdict(list); sz = collections.defaultdict(list)
for r in rows("db/zone_stores.csv"):
    zs[r["ZONE_ID"]].append(r["STORE_ID"]); sz[r["STORE_ID"]].append(r["ZONE_ID"])
zones = {r["ID"]: (r["NAME"], int(r["POPULATION"])) for r in rows("db/zones.csv")}
teams = {r["ID"]: r["NAME"] for r in rows("db/teams.csv")}
stores = {r["ID"]: r for r in rows("db/stores.csv")}
owner = {sid: teams.get(s["OWNER_ID"]) for sid, s in stores.items()}
by = collections.defaultdict(dict)
for r in rows("stores_by_tick.csv"):
    by[r["store_id"]][int(r["tick"])] = r
mine = [sid for sid, o in owner.items() if o == TEAM]
for sid in mine:
    print(f"\n=== {stores[sid]['NAME']} ({TEAM}), raft {stores[sid]['SHELF_CAPACITY']}")
    for z in sz[sid]:
        name, pop = zones[z]
        mates = [s for s in zs[z] if owner[s]]
        print(f"  zona {name}: populatie {pop}, magazine cu proprietar {len(mates)} din {len(zs[z])}")
        print("    tick  " + "  ".join(f"{(owner[s] or '-')[:12]:>22s}" for s in mates))
        print("          " + "  ".join(f"{'rating pret vandut/cerut':>22s}" for s in mates))
        for t in TICKS:
            cells = []
            for s in mates:
                r = by[s].get(t)
                cells.append(f"{float(r['rating'] or 0):5.2f} {float(r['price'] or 0):4.0f} {int(float(r['sold'] or 0)):5d}/{int(float(r['demanded'] or 0)):5d}" if r else " " * 22)
            print(f"    {t:4d}  " + "  ".join(f"{c:>22s}" for c in cells))
