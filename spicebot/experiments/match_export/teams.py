# ruff: noqa  (one-off analysis script: python3 -I teams.py <unpacked match export>)
import collections
import csv
import json
import statistics as st
import sys

D = sys.argv[1]
def rows(name):
    with open(f"{D}/{name}", newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))
teams = {r["ID"]: r["NAME"] for r in rows("db/teams.csv")}
zones = {r["ID"]: int(r["POPULATION"]) for r in rows("db/zones.csv")}
zs = collections.defaultdict(list); sz = collections.defaultdict(list)
for r in rows("db/zone_stores.csv"):
    zs[r["ZONE_ID"]].append(r["STORE_ID"]); sz[r["STORE_ID"]].append(r["ZONE_ID"])
stores = {r["ID"]: r for r in rows("db/stores.csv")}
owner = {sid: teams.get(s["OWNER_ID"]) for sid, s in stores.items()}
rounds = rows("db/auction_rounds.csv")
paid = collections.Counter(); price_of = {}
for i, r in enumerate(rounds):
    if r["WINNER_TEAM_ID"]:
        paid[teams[r["WINNER_TEAM_ID"]]] += int(r["WINNING_BID"]); price_of[r["STORE_ID"]] = (int(r["WINNING_BID"]), i + 1)
res = {r["TEAM_NAME"]: r for r in rows("db/team_results.csv")}
# customers at equal ratings
def cust0(sid):
    return sum(zones[z] / sum(1 for s in zs[z] if owner[s]) for z in sz[sid])
sbt = rows("stores_by_tick.csv")
per = collections.defaultdict(lambda: collections.defaultdict(list))
for r in sbt:
    if r["sold"] == "": continue
    p = per[r["store_id"]]
    p["tick"].append(int(r["tick"])); p["price"].append(float(r["price"]) if r["price"] else None)
    p["sold"].append(int(r["sold"] or 0)); p["dem"].append(int(r["demanded"] or 0)); p["rev"].append(float(r["revenue"] or 0))
    p["rating"].append(float(r["rating"]) if r["rating"] else None); p["stock"].append(int(r["stock_after_tick"] or 0))
con = rows("db/contracts.csv")
supply = collections.defaultdict(lambda: dict(cost=0.0, refund=0.0, n=0, cancelled=0, qp=0.0, q=0, dur=[], prem=[]))
sup_price = {r["ID"]: int(r["PRICE_PER_UNIT"]) for r in rows("db/suppliers.csv")}
for c in con:
    t = teams[c["TEAM_ID"]]; s = supply[t]
    q, p, d = int(c["QUANTITY_PER_TICK"]), int(c["OFFERED_PRICE"]), int(c["DURATION_TICKS"])
    s["cost"] += q * p * d; s["n"] += 1; s["qp"] += q * p * d; s["q"] += q * d; s["dur"].append(d)
    s["prem"].append(p - sup_price[c["SUPPLIER_ID"]])
    if c["STATUS"] == "CANCELLED":
        s["cancelled"] += 1
        if c["START_TICK"]:
            rem = max(0, d - (int(c["CANCELLED_TICK"]) - int(c["START_TICK"])))
        else:
            rem = d
        s["refund"] += 0.8 * q * p * rem
out = []
for team, r in res.items():
    my = [sid for sid, o in owner.items() if o == team]
    sold = sum(sum(per[s]["sold"]) for s in my); dem = sum(sum(per[s]["dem"]) for s in my); rev = sum(sum(per[s]["rev"]) for s in my)
    s = supply[team]
    net = s["cost"] - s["refund"]
    out.append(dict(team=team, score=int(r["FINAL_SCORE"]), paid=paid[team], stores=len(my),
        cust0=sum(cust0(x) for x in my), sold=sold, fill=sold / dem if dem else 0, price=rev / sold if sold else 0,
        ucost=net / sold if sold else 0, n=s["n"], canc=s["cancelled"], prem=st.mean(s["prem"]) if s["prem"] else 0,
        dur=st.mean(s["dur"]) if s["dur"] else 0, list_paid=s["qp"] / s["q"] if s["q"] else 0,
        rating_end=st.mean(float(stores[x]["CURRENT_RATING"]) for x in my) if my else 0,
        profit=int(r["FINAL_SCORE"]) - 100000 + paid[team]))
out.sort(key=lambda o: -o["score"])
print("loc echipa                 scor     platit  mag  cl0  vandute  servit  pret  cost/u  marja  profit/cl0  contr  anul  prima  durata  rating")
for i, o in enumerate(out, 1):
    print(f"{i:2d} {o['team'][:20]:20s} {o['score']:9,d} {o['paid']:7,d} {o['stores']:3d} {o['cust0']:5.0f} {o['sold']:8,d} {o['fill']:6.1%} {o['price']:5.1f} {o['ucost']:6.2f} {o['price']-o['ucost']:6.2f} {o['profit']/max(1,o['cust0']):10.0f} {o['n']:6d} {o['canc']:5d} {o['prem']:5.2f} {o['dur']:6.1f} {o['rating_end']:6.2f}")
json.dump(dict(out=out), open(sys.argv[2], "w"), indent=1)
print()
print("magazin  proprietar            pret  runda  zone(pop/mag.vandute)                 cl0  shelf")
for sid in sorted(stores, key=lambda s: -cust0(s) if owner[s] else 0):
    if not owner[sid]: continue
    z = ", ".join(f"T{int(x):02d} {zones[x]}/{sum(1 for s in zs[x] if owner[s])}" for x in sz[sid])
    print(f"{stores[sid]['NAME'][-2:]:>4s}     {owner[sid][:20]:20s} {price_of[sid][0]:6,d}  {price_of[sid][1]:3d}   {z:36s} {cust0(sid):5.0f}  {stores[sid]['SHELF_CAPACITY']}")
