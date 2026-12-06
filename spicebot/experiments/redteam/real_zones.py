# ruff: noqa  (one-off analysis of a practice-match export: python3 -I real_zones.py <export dir> [team names])
"""Zones of an exported match: every store's price, units, rating and profit by window; dumpers and dead stores."""
import csv, sys, statistics as st
from collections import defaultdict
from pathlib import Path

root = Path(sys.argv[1])
show = sys.argv[2].split(",") if len(sys.argv) > 2 and sys.argv[2] else []
WIN = ((2, 50), (51, 150), (151, 300), (301, 500))
def rows(name):
    with open(root / name, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))
teams = {r["ID"]: r["NAME"] for r in rows("db/teams.csv")}
zones = {r["ID"]: r for r in rows("db/zones.csv")}
stores = {r["ID"]: r for r in rows("db/stores.csv")}
owner = {sid: teams.get(s["OWNER_ID"]) for sid, s in stores.items()}
zs = defaultdict(list); sz = defaultdict(list)
for r in rows("db/zone_stores.csv"):
    zs[r["ZONE_ID"]].append(r["STORE_ID"]); sz[r["STORE_ID"]].append(r["ZONE_ID"])
sup_price = {r["ID"]: int(r["PRICE_PER_UNIT"]) for r in rows("db/suppliers.csv")}
# unit cost per team (net of refunds, per unit sold), as experiments/match_export/teams.py
cost = defaultdict(float); refund = defaultdict(float)
for c in rows("db/contracts.csv"):
    t = teams[c["TEAM_ID"]]; q, p, d = int(c["QUANTITY_PER_TICK"]), int(c["OFFERED_PRICE"]), int(c["DURATION_TICKS"])
    cost[t] += q * p * d
    if c["STATUS"] == "CANCELLED":
        rem = max(0, d - (int(c["CANCELLED_TICK"]) - int(c["START_TICK"]))) if c["START_TICK"] else d
        refund[t] += 0.8 * q * p * rem
T = defaultdict(dict)
for r in rows("stores_by_tick.csv"):
    T[r["store_id"]][int(r["tick"])] = r
def f(x, d=0.0): return float(x) if x not in ("", None) else d
sold_team = defaultdict(float)
for sid, o in owner.items():
    if o:
        sold_team[o] += sum(f(r["sold"]) for r in T[sid].values())
ucost = {t: (cost[t] - refund[t]) / sold_team[t] if sold_team[t] else float("nan") for t in teams.values()}
def cust0(sid):
    return sum(int(zones[z]["POPULATION"]) / max(1, sum(1 for s in zs[z] if owner[s])) for z in sz[sid])
def win(sid, a, b):
    rr = [T[sid][t] for t in range(a, b + 1) if t in T[sid]]
    sold = sum(f(x["sold"]) for x in rr); rev = sum(f(x["revenue"]) for x in rr); dem = sum(f(x["demanded"]) for x in rr)
    n = max(1, len(rr))
    price = rev / sold if sold else float("nan")
    rating = f(T[sid][max(t for t in T[sid] if t <= b)]["rating"])
    profit = (rev - sold * ucost[owner[sid]]) / n
    return price, sold / n, rating, profit, dem / n
# classify stores
print("unit cost per team:", ", ".join(f"{t} {c:.1f}" for t, c in sorted(ucost.items(), key=lambda kv: kv[1]) if c == c))
dumpers, dead = [], []
for sid, o in owner.items():
    if not o: continue
    rr = [r for t, r in T[sid].items() if t >= 2]
    sold = sum(f(x["sold"]) for x in rr); rev = sum(f(x["revenue"]) for x in rr); dem = sum(f(x["demanded"]) for x in rr)
    price = rev / sold if sold else float("nan")
    if sold and price <= 1.05 * ucost[o]:
        dumpers.append((sid, o, price, ucost[o], sold))
    if dem and sold < 0.3 * dem or not sold:
        dead.append((sid, o, sold, dem, f(stores[sid]["CURRENT_RATING"])))
print("stores sold at no more than 5% over the team's unit cost, whole game:", [(stores[s]["NAME"], o, round(p, 1), round(c, 1), int(q)) for s, o, p, c, q in dumpers])
print("stores that served under 30% of their demand:", [(stores[s]["NAME"], o, int(q), int(d), round(r, 2), round(cust0(s))) for s, o, q, d, r in dead])
dump_ids = {s for s, *_ in dumpers}; dead_ids = {s for s, *_ in dead}
def tag(sid):
    return "DUMP" if sid in dump_ids else "DEAD" if sid in dead_ids else ""
print()
print(f"{'zone':<10} {'store':<11} {'owner':<16} {'cust0':>5} {'tag':<4} | " + " | ".join(f"t{a}-{b}: price units rating profit/t" for a, b in WIN))
for z in sorted(zones, key=int):
    members = [s for s in zs[z] if owner[s]]
    if show and not any(owner[s] in show or stores[s]["NAME"] in show for s in members):
        continue
    for s in sorted(members, key=lambda s: -cust0(s)):
        cells = []
        for a, b in WIN:
            p, u, r, pr, d = win(s, a, b)
            cells.append(f"{p:5.1f} {u:5.0f} {r:4.2f} {pr:6.0f}")
        zn = zones[z]["NAME"] + "/" + zones[z]["POPULATION"]
        other = "+".join(zones[o]["NAME"].split()[-1] for o in sz[s] if o != z)
        print(f"{zn:<10} {stores[s]['NAME'][:11]:<11} {owner[s][:16]:<16} {cust0(s):5.0f} {tag(s):<4} | " + " | ".join(cells) + (f"   (also {other})" if other else ""))
    print()
# single-zone stores: with a dumper in the zone, with a dead store, with neither
groups = defaultdict(list)
for sid, o in owner.items():
    if not o or sid in dump_ids or sid in dead_ids:
        continue
    mates = {m for z in sz[sid] for m in zs[z] if m != sid and owner[m]}
    kind = "next to a dumper" if mates & dump_ids else "next to a dead store" if mates & dead_ids else "neither"
    groups[kind].append(sid)
print("stores by neighbourhood (mean over stores): profit per tick and per initial customer, price, rating at the end of the window")
for kind, ids in groups.items():
    line = f"  {kind:<22} n={len(ids):2d} "
    for a, b in WIN:
        vals = [win(s, a, b) for s in ids]
        ppc = st.fmean(v[3] / cust0(s) for v, s in zip(vals, ids))
        line += f"| t{a}-{b}: {st.fmean(v[0] for v in vals if v[0] == v[0]):5.1f} cr, rating {st.fmean(v[2] for v in vals):4.2f}, {ppc:5.2f}/cust/t "
    print(line)
