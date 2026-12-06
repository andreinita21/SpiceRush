import sys, collections
sys.path.insert(0, "/tmp/claude-1000/s/884759033213/scratchpad/agentA")
from base import all_matches, rows, MATCHES
Ms = dict(all_matches())
M = Ms["g17"]
con = rows(M["dir"], "db/contracts.csv")
print("statuses:", collections.Counter(c["STATUS"] for c in con))
print("start empty:", collections.Counter((c["STATUS"], c["START_TICK"] == "", c["CANCELLED_TICK"] == "") for c in con))
# sample cancelled contracts
k = 0
for c in con:
    if c["STATUS"] == "CANCELLED" and k < 6:
        print({kk: c[kk] for kk in ("TEAM_ID", "SUBMITTED_TICK", "QUANTITY_PER_TICK", "OFFERED_PRICE", "DURATION_TICKS", "START_TICK", "END_TICK", "STATUS", "CANCELLED_TICK")}); k += 1
print("other statuses sample:")
seen = set()
for c in con:
    key = (c["STATUS"], c["START_TICK"] == "")
    if key not in seen:
        seen.add(key); print({kk: c[kk] for kk in ("TEAM_ID", "SUBMITTED_TICK", "QUANTITY_PER_TICK", "OFFERED_PRICE", "DURATION_TICKS", "START_TICK", "END_TICK", "STATUS", "CANCELLED_TICK")})
# sales per team per tick
sales = rows(M["dir"], "db/sales.csv")
print("sales ticks:", min(int(s["TICK"]) for s in sales), max(int(s["TICK"]) for s in sales), "rows", len(sales))
rev = collections.defaultdict(lambda: collections.Counter())
for s in sales:
    rev[M["owner"][s["STORE_ID"]]][int(s["TICK"])] += float(s["REVENUE"])
# check revenue identity vs teams_by_tick total_revenue
team = "Diana 2"
tb = M["tbt"][team]
for t in range(1, 8):
    print(t, "rev tbt diff", tb[t]["rev"] - tb[t - 1]["rev"], "sales rev", rev[team][t], "bal", tb[t]["balance"], "score", tb[t]["score"], "stock", tb[t]["stock"])
