# ruff: noqa  (one-off analysis script: python3 -I suppliers.py <unpacked match export>)
import collections
import csv
import json
import sys

D = sys.argv[1]
def rows(name):
    with open(f"{D}/{name}", newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))
teams = {r["ID"]: r["NAME"] for r in rows("db/teams.csv")}
sup = {r["ID"]: (r["NAME"], int(r["PRICE_PER_UNIT"]), int(r["CAPACITY_PER_TICK"])) for r in rows("db/suppliers.csv")}
con = rows("db/contracts.csv")
# units contracted per team per supplier (qty * active ticks)
mix = collections.defaultdict(lambda: collections.Counter())
for c in con:
    if not c["START_TICK"]: continue
    start = int(c["START_TICK"]); end = int(c["END_TICK"]); canc = int(c["CANCELLED_TICK"]) if c["CANCELLED_TICK"] else None
    last = min(end, canc if canc is not None else end)
    deliveries = max(0, last - start)
    mix[teams[c["TEAM_ID"]]][c["SUPPLIER_ID"]] += int(c["QUANTITY_PER_TICK"]) * deliveries
print("Ponderea unitatilor livrate pe furnizor (pret de lista):")
print("echipa               " + " ".join(f"{sup[s][0][-2:]}({sup[s][1]})" for s in sorted(sup, key=int)))
ME = sys.argv[2] if len(sys.argv) > 2 else "Byte M3 Pro"
order = sys.argv[3].split(",") if len(sys.argv) > 3 else ["Nutmeg House", "Clove House", "Ioan 1", "Stefan 1", "Byte M3 Pro", "Sumac House", "Andreea (Andrei era ocupat)", "Fennel House", "Ioan 2", "Anise House", "Octabot", "Cardamom House", "Mace House"]
for t in order:
    tot = sum(mix[t].values()) or 1
    print(f"{t[:20]:20s} " + " ".join(f"{100*mix[t][s]/tot:5.0f}%" for s in sorted(sup, key=int)))
# usage of cheap suppliers over time from snapshots
print("\nCapacitate folosita la furnizori pe tick (din snapshots):")
ticks = {}
with open(f"{D}/snapshots.jsonl", encoding="utf-8") as fh:
    for line in fh:
        s = json.loads(line)
        ticks[s["tick"]] = {str(x.get("id")): x for x in s["suppliers"]}
first = next(iter(ticks.values())); print(" campuri furnizor:", list(next(iter(first.values())).keys()))
for t in sorted(ticks):
    if t in (1, 2, 3, 5, 10, 20, 50, 100, 200, 300, 396) or t == max(ticks):
        row = ticks[t]
        print(f" t{t:3d} " + " ".join(f"{sup[s][0][-2:]}:{row[s].get('usedCapacity', row[s].get('used', '?'))}/{sup[s][2]}" for s in sorted(sup, key=int) if s in row))
# our contracts
me = [c for c in con if teams[c["TEAM_ID"]] == ME]
print(f"\nContractele noastre: {len(me)}")
by = collections.Counter(); queued = 0; late = 0
for c in me:
    by[(sup[c["SUPPLIER_ID"]][0], int(c["OFFERED_PRICE"]))] += int(c["QUANTITY_PER_TICK"]) * int(c["DURATION_TICKS"])
    if not c["START_TICK"]: queued += 1
    elif int(c["START_TICK"]) > int(c["SUBMITTED_TICK"]) + 1: late += 1
print(" niciodata activate:", queued, "| activate cu intarziere:", late)
tot = sum(by.values())
for k, v in sorted(by.items(), key=lambda x: -x[1]): print(f"  {k[0]} la {k[1]}: {100*v/tot:.0f}% din unitati-tick platite")
print(" primele 14 contracte:")
for c in me[:14]:
    print("  ", {k: c[k] for k in ("SUBMITTED_TICK", "STORE_ID", "SUPPLIER_ID", "QUANTITY_PER_TICK", "OFFERED_PRICE", "DURATION_TICKS", "START_TICK", "STATUS", "CANCELLED_TICK")})
# who holds Drill 02 / 03 over time
print("\nCine tine furnizorii de 18 (unitati/tick active), pe tick:")
for t in (2, 10, 50, 150, 300, 450):
    hold = collections.Counter()
    for c in con:
        if c["SUPPLIER_ID"] in ("2", "3") and c["START_TICK"]:
            start = int(c["START_TICK"]); end = int(c["END_TICK"]); canc = int(c["CANCELLED_TICK"]) if c["CANCELLED_TICK"] else 10**9
            if start <= t < min(end, canc): hold[teams[c["TEAM_ID"]]] += int(c["QUANTITY_PER_TICK"])
    print(f" t{t}: total {sum(hold.values())}/3079  " + ", ".join(f"{k[:10]} {v}" for k, v in hold.most_common(9)))
