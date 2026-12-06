# ruff: noqa  (one-off analysis script: python3 -I auction.py <unpacked match export> [team to highlight])
"""Auction tactics in a match export: every round (bidders, winning bid, runner-up, when the
winning bid arrived), and every team's bidding style (how late, how high, on which stores)."""
import csv, sys, collections, statistics as st
from datetime import datetime
D = sys.argv[1]; ME = sys.argv[2] if len(sys.argv) > 2 else "Byte M3 Pro"
def rows(name):
    with open(f"{D}/{name}", newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))
def ts(s):
    return datetime.strptime(s[:26].ljust(26, "0") if "." in s else s + ".000000", "%Y-%m-%d %H:%M:%S.%f").timestamp()
teams = {r["ID"]: r["NAME"] for r in rows("db/teams.csv")}
zones = {r["ID"]: int(r["POPULATION"]) for r in rows("db/zones.csv")}
zs = collections.defaultdict(list); sz = collections.defaultdict(list)
for r in rows("db/zone_stores.csv"):
    zs[r["ZONE_ID"]].append(r["STORE_ID"]); sz[r["STORE_ID"]].append(r["ZONE_ID"])
stores = {r["ID"]: r for r in rows("db/stores.csv")}
owner = {sid: teams.get(s["OWNER_ID"]) for sid, s in stores.items()}
def cust(sid):
    return sum(zones[z] / max(1, sum(1 for s in zs[z] if owner[s])) for z in sz[sid])
def pop(sid):
    return sum(zones[z] for z in sz[sid])
rounds = sorted(rows("db/auction_rounds.csv"), key=lambda r: int(r["ID"]))
bids = collections.defaultdict(list)
for b in rows("db/auction_bids.csv"):
    bids[b["ROUND_ID"]].append((ts(b["TIMESTAMP"]), teams[b["TEAM_ID"]], int(b["AMOUNT"])))
cash = collections.defaultdict(lambda: 100000); slots = collections.defaultdict(lambda: 2)
style = collections.defaultdict(lambda: collections.defaultdict(list))
print("rd mag zone clienti  castigator            pret    al2lea   diferenta  ofertanti oferte  ultima_oferta_castig(s inainte de final)  cash_max_rival_cu_loc  bogati(>=50k,loc)")
allteams = set(teams.values())
out = []
for i, r in enumerate(rounds, 1):
    bl = sorted(bids.get(r["ID"], []))
    end = ts(r["END_TIME"]); start = ts(r["START_TIME"])
    win = teams.get(r["WINNER_TEAM_ID"]); price = int(r["WINNING_BID"] or 0)
    best = collections.defaultdict(int); last_t = {}
    for t, team, amt in bl:
        best[team] = max(best[team], amt); last_t[team] = t
    others = sorted((a for tm, a in best.items() if tm != win), reverse=True)
    second = others[0] if others else 0
    wt = max((t for t, tm, a in bl if tm == win and a == price), default=None)
    rich = sorted((cash[t] for t in allteams if slots[t] > 0 and t != win), reverse=True)
    nrich = sum(1 for c in rich if c >= 50000)
    sid = r["STORE_ID"]
    print(f"{i:2d} {stores[sid]['NAME'][-3:]:>3s} {len(sz[sid])}z {cust(sid):5.0f}  {str(win)[:20]:20s} {price:7,d} {second:8,d} {price-second:9,d}   {len(best):3d}     {len(bl):3d}    {(end-wt) if wt else float('nan'):6.2f}   {rich[0] if rich else 0:8,d}  {nrich:3d}{'   <== NOI' if win == ME else ''}")
    out.append(dict(i=i, sid=sid, zones=len(sz[sid]), cust=cust(sid), pop=pop(sid), price=price, second=second, nrich=nrich, richest=rich[0] if rich else 0, win=win))
    for team, amt in best.items():
        s = style[team]
        s["share"].append(amt / max(1, cash[team])); s["late"].append(end - last_t[team]); s["n"].append(sum(1 for _, tm, _ in bl if tm == team))
        s["first"].append(min(t for t, tm, _ in bl if tm == team) - start); s["cust"].append(cust(sid)); s["won"].append(team == win)
        s["zones"].append(len(sz[sid]))
    if win:
        cash[win] -= price; slots[win] -= 1
print()
print("echipa                 runde licitate  castigate  oferte/runda  ultima oferta (s inainte de final: mediana, min)  prima oferta (s de la start, mediana)  oferta max / cash (mediana, max)  clienti medii ai magazinelor licitate  %2zone")
for team, s in sorted(style.items(), key=lambda kv: -sum(kv[1]["won"])):
    print(f"{team[:22]:22s} {len(s['n']):5d} {sum(s['won']):10d} {st.mean(s['n']):12.1f} {st.median(s['late']):18.2f} {min(s['late']):6.2f} {st.median(s['first']):26.1f} {st.median(s['share']):22.2f} {max(s['share']):5.2f} {st.mean(s['cust']):22.0f} {100*sum(1 for z in s['zones'] if z>1)/len(s['zones']):14.0f}%")
two = [o for o in out if o["zones"] > 1 and o["price"] > 0]; one = [o for o in out if o["zones"] == 1 and o["price"] > 0]
print(f"\nMagazine cu 2 zone: {len(two)}, pret median {st.median(o['price'] for o in two):,.0f}, pret/client median {st.median(o['price']/o['cust'] for o in two):.0f}, diferenta mediana fata de al doilea {st.median(o['price']-o['second'] for o in two):,.0f}")
print(f"Magazine cu 1 zona: {len(one)}, pret median {st.median(o['price'] for o in one):,.0f}, pret/client median {st.median(o['price']/o['cust'] for o in one):.0f}, diferenta mediana fata de al doilea {st.median(o['price']-o['second'] for o in one):,.0f}")
for lo, hi in ((1, 10), (11, 20), (21, 30), (31, 40)):
    t2 = [o for o in two if lo <= o["i"] <= hi]; o1 = [o for o in one if lo <= o["i"] <= hi]
    print(f"  rundele {lo}-{hi}: 2 zone: n={len(t2)} pret median {st.median([o['price'] for o in t2]) if t2 else 0:,.0f} | 1 zona: n={len(o1)} pret median {st.median([o['price'] for o in o1]) if o1 else 0:,.0f} | bogati cu loc (mediana) {st.median([o['nrich'] for o in t2+o1]) if t2+o1 else 0}")
