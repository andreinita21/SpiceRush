# ruff: noqa  (one-off analysis of a practice-match export: python3 -I real_supply.py <export dir> [team names])
"""Supply of named teams in an exported match: suppliers used, premiums, cancellations, queue events."""
import csv, sys
from collections import defaultdict, Counter
from pathlib import Path
root = Path(sys.argv[1]); names = sys.argv[2].split(",")
def rows(name):
    with open(root / name, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))
teams = {r["ID"]: r["NAME"] for r in rows("db/teams.csv")}
sup = {r["ID"]: r for r in rows("db/suppliers.csv")}
print("suppliers:", ", ".join(f"{s['NAME']} list {s['PRICE_PER_UNIT']} cap {s['CAPACITY_PER_TICK']}" for s in sorted(sup.values(), key=lambda s: int(s['PRICE_PER_UNIT']))))
con = rows("db/contracts.csv")
by = defaultdict(list)
for c in con:
    by[teams[c["TEAM_ID"]]].append(c)
cheapest = min(int(s["PRICE_PER_UNIT"]) for s in sup.values())
print(f"{'team':<16} {'n':>4} {'cheap%':>6} {'prem':>5} {'canc%':>5} {'roll%':>5} {'early%':>6} {'queuedcancel':>12} {'qloss':>7} {'wait>0%':>7} {'meanwait':>8} {'D med':>5} {'never':>5}")
for t in names + [n for n in by if n not in names]:
    cs = by.get(t, [])
    if not cs: continue
    units = sum(int(c["QUANTITY_PER_TICK"]) * int(c["DURATION_TICKS"]) for c in cs)
    cheap = sum(int(c["QUANTITY_PER_TICK"]) * int(c["DURATION_TICKS"]) for c in cs if int(sup[c["SUPPLIER_ID"]]["PRICE_PER_UNIT"]) == cheapest)
    prem = sum((int(c["OFFERED_PRICE"]) - int(sup[c["SUPPLIER_ID"]]["PRICE_PER_UNIT"])) * int(c["QUANTITY_PER_TICK"]) * int(c["DURATION_TICKS"]) for c in cs) / units
    canc = [c for c in cs if c["STATUS"] == "CANCELLED"]
    roll = [c for c in canc if c["START_TICK"] and int(c["END_TICK"]) - int(c["CANCELLED_TICK"]) == 1]
    early = [c for c in canc if c["START_TICK"] and int(c["END_TICK"]) - int(c["CANCELLED_TICK"]) > 1]
    qc = [c for c in canc if not c["START_TICK"]]
    qloss = sum(0.2 * int(c["QUANTITY_PER_TICK"]) * int(c["OFFERED_PRICE"]) * int(c["DURATION_TICKS"]) for c in qc)
    started = [c for c in cs if c["START_TICK"]]
    waits = [int(c["START_TICK"]) - int(c["SUBMITTED_TICK"]) - 1 for c in started]
    never = sum(1 for c in cs if not c["START_TICK"] and c["STATUS"] != "CANCELLED")
    durs = sorted(int(c["DURATION_TICKS"]) for c in cs)
    print(f"{t[:16]:<16} {len(cs):>4} {100*cheap/units:6.0f} {prem:5.2f} {100*len(canc)/len(cs):5.0f} {100*len(roll)/len(cs):5.0f} {100*len(early)/len(cs):6.0f} {len(qc):>12} {qloss:7.0f} {100*sum(1 for w in waits if w>0)/max(1,len(waits)):7.1f} {sum(waits)/max(1,len(waits)):8.2f} {durs[len(durs)//2]:>5} {never:>5}")
# hand-overs: a named team frees capacity (cancel) and another named team's contract at the same supplier activates next tick
ids = {t for t, n in teams.items() if n in names}
free = defaultdict(list)
for c in con:
    if c["STATUS"] == "CANCELLED" and c["START_TICK"]:
        free[(c["SUPPLIER_ID"], int(c["CANCELLED_TICK"]))].append(c)
pairs = Counter()
for c in con:
    if not c["START_TICK"]: continue
    key = (c["SUPPLIER_ID"], int(c["START_TICK"]) - 1)
    for f in free.get(key, []):
        a, b = teams[f["TEAM_ID"]], teams[c["TEAM_ID"]]
        pairs[(a in names, b in names, a == b)] += 1
print("capacity freed by a cancellation and taken at the next queue step: (freer named, taker named, same team) ->", dict(pairs))
