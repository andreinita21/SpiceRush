# ruff: noqa  (one-off analysis script: python3 -I late_jump.py <export> [<export> ...])
"""How far above the bid visible shortly before the deadline does a round close? For every round of
every export: the rivals' best bid visible `LAG` seconds before the end against their final best
bid (our own teams' bids left out)."""
import csv, sys, collections, statistics as st
from datetime import datetime
OURS = {"Byte M3 Pro", "Byte M3 Pro 2"}
def ts(s):
    return datetime.strptime(s[:26] if "." in s else s + ".000000", "%Y-%m-%d %H:%M:%S.%f").timestamp()
rowsall = []
for D in sys.argv[1:]:
    def rows(name):
        with open(f"{D}/{name}", newline="", encoding="utf-8") as fh:
            return list(csv.DictReader(fh))
    teams = {r["ID"]: r["NAME"] for r in rows("db/teams.csv")}
    zs = collections.defaultdict(list); sz = collections.defaultdict(list)
    for r in rows("db/zone_stores.csv"):
        zs[r["ZONE_ID"]].append(r["STORE_ID"]); sz[r["STORE_ID"]].append(r["ZONE_ID"])
    zones = {r["ID"]: int(r["POPULATION"]) for r in rows("db/zones.csv")}
    bids = collections.defaultdict(list)
    for b in rows("db/auction_bids.csv"):
        bids[b["ROUND_ID"]].append((ts(b["TIMESTAMP"]), teams[b["TEAM_ID"]], int(b["AMOUNT"])))
    for i, r in enumerate(sorted(rows("db/auction_rounds.csv"), key=lambda r: int(r["ID"])), 1):
        end = ts(r["END_TIME"]); bl = [b for b in sorted(bids.get(r["ID"], [])) if b[1] not in OURS]
        final = max((a for _, _, a in bl), default=0)
        for lag in (0.3, 0.6, 1.0):
            vis = max((a for t, _, a in bl if t <= end - lag), default=0)
            rowsall.append(dict(game=D.rstrip("/").split("/")[-1][16:22], rd=i, zones=len(sz[r["STORE_ID"]]), pop=sum(zones[z] for z in sz[r["STORE_ID"]]),
                                lag=lag, vis=vis, final=final, n_late=sum(1 for t, _, a in bl if t > end - lag)))
def q(xs, p):
    xs = sorted(xs); return xs[min(len(xs) - 1, int(p * len(xs)))] if xs else 0
for lag in (0.3, 0.6, 1.0):
    R = [x for x in rowsall if x["lag"] == lag and x["final"] > 0]
    print(f"\n=== ce se vede cu {lag}s inainte de final, fata de inchidere ({len(R)} runde cu oferte ale rivalilor)")
    for name, sel in (("2 zone", lambda x: x["zones"] > 1), ("1 zona", lambda x: x["zones"] == 1)):
        S = [x for x in R if sel(x)]
        same = [x for x in S if x["final"] == x["vis"]]
        up = [x for x in S if x["final"] > x["vis"]]
        print(f" {name}: {len(S)} runde | pretul nu mai creste in {len(same)} ({len(same)/len(S):.0%}) | creste in {len(up)}")
        for label, cond in (("vizibil = 0 (nimeni)", lambda x: x["vis"] == 0), ("vizibil 1..999", lambda x: 0 < x["vis"] < 1000), ("vizibil 1.000..19.999", lambda x: 1000 <= x["vis"] < 20000), ("vizibil >= 20.000", lambda x: x["vis"] >= 20000)):
            G = [x for x in S if cond(x)]
            if not G: continue
            d = [x["final"] - x["vis"] for x in G]; ratio = [x["final"] / x["vis"] for x in G if x["vis"] > 0]
            print(f"    {label:22s} n={len(G):2d} | fara crestere {sum(1 for v in d if v == 0):2d} | crestere: mediana {q(d, .5):7,d}  p75 {q(d, .75):7,d}  p90 {q(d, .9):7,d}  max {max(d):7,d}" + (f" | final/vizibil: mediana {q(ratio, .5):.2f} p75 {q(ratio, .75):.2f} p90 {q(ratio, .9):.2f}" if ratio else f" | final: mediana {q([x['final'] for x in G], .5):,} p75 {q([x['final'] for x in G], .75):,} max {max(x['final'] for x in G):,}"))
