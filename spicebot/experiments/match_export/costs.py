# ruff: noqa  (one-off analysis script: python3 -I costs.py <unpacked match export>)
import collections
import csv
import statistics as st
import sys

D = sys.argv[1]
def rows(name):
    with open(f"{D}/{name}", newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))
teams = {r["ID"]: r["NAME"] for r in rows("db/teams.csv")}
sup = {r["ID"]: int(r["PRICE_PER_UNIT"]) for r in rows("db/suppliers.csv")}
stores = {r["ID"]: r for r in rows("db/stores.csv")}
owner = {sid: teams.get(s["OWNER_ID"]) for sid, s in stores.items()}
sold = collections.Counter()
for r in rows("db/sales.csv"):
    sold[owner[r["STORE_ID"]]] += int(r["ITEMS_SOLD"])
endstock = collections.Counter()
for r in rows("stores_by_tick.csv"):
    if r["tick"] == "500": endstock[r["owner"]] += int(r["stock_after_tick"] or 0)
A = collections.defaultdict(lambda: collections.Counter()); durs = collections.defaultdict(list)
for c in rows("db/contracts.csv"):
    t = teams[c["TEAM_ID"]]; q, p, d = int(c["QUANTITY_PER_TICK"]), int(c["OFFERED_PRICE"]), int(c["DURATION_TICKS"])
    a = A[t]; a["paid"] += q * p * d; a["n"] += 1
    sub = int(c["SUBMITTED_TICK"])
    if c["START_TICK"]:
        s0 = int(c["START_TICK"]); end = int(c["END_TICK"]); canc = int(c["CANCELLED_TICK"]) if c["CANCELLED_TICK"] else None
        last = min(end, canc) if canc is not None else end
        deliv = max(0, last - s0); a["delivered"] += q * deliv; a["list"] += q * deliv * sup[c["SUPPLIER_ID"]]; a["offer"] += q * deliv * p
        if canc is not None: a["refund"] += int(0.8 * q * p * max(0, d - (canc - s0)))
        durs[t].append((sub, d, deliv))
    else:
        a["queued_n"] += 1
        if c["STATUS"] == "CANCELLED": a["refund"] += int(0.8 * q * p * d)
        else: a["queued_lost"] += q * p * d
print("echipa               platit brut   rambursat  livrate   lista/u  oferta/u  cost net/u livrat  supracost  pierdute(waste)  la coada  bani pierduti coada")
for t in ["Nutmeg House", "Clove House", "Ioan 1", "Stefan 1", "Byte M3 Pro", "Sumac House", "Andreea (Andrei era ocupat)", "Fennel House", "Ioan 2", "Octabot"]:
    a = A[t]; d = a["delivered"] or 1
    net = a["paid"] - a["refund"]
    print(f"{t[:20]:20s} {a['paid']:10,d} {a['refund']:10,d} {d:8,d}  {a['list']/d:7.2f}  {a['offer']/d:7.2f}  {net/d:10.2f}       {net/d/(a['offer']/d)-1:6.1%}   {d-sold[t]-endstock[t]:8,d} ({(d-sold[t]-endstock[t])/d:5.1%})  {a['queued_n']:4d}  {a['queued_lost']:8,d}")
print("\nDurata contractelor pe perioade (mediana; livrari efective / durata):")
for t in ["Byte M3 Pro", "Nutmeg House", "Ioan 1", "Stefan 1"]:
    line = f"{t[:14]:14s}"
    for a, b in ((0, 10), (11, 30), (31, 60), (61, 150), (151, 300), (301, 500)):
        x = [(d, dl) for s, d, dl in durs[t] if a <= s <= b]
        if x: line += f" | t{a}-{b}: n={len(x)} D={st.median(d for d, _ in x):.0f} livr={sum(dl for _, dl in x)/sum(d for d, _ in x):.0%}"
    print(line)
# our balance in the first 40 ticks
print("\nSoldul nostru si al lui Nutmeg/Ioan 1 la inceput:")
T = collections.defaultdict(dict)
for r in rows("teams_by_tick.csv"): T[r["team"]][int(r["tick"])] = r
for t in (0, 1, 2, 3, 5, 8, 10, 15, 20, 30, 40, 60, 100):
    print(f" t{t:3d} " + "  ".join(f"{n[:8]}: {int(float(T[n][t]['balance'])):>7,d}" for n in ("Byte M3 Pro", "Nutmeg House", "Ioan 1", "Clove House", "Stefan 1") if t in T[n]))
