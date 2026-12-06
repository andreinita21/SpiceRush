import sys, collections, math
sys.path.insert(0, "/tmp/claude-1000/s/884759033213/scratchpad/agentA")
from base import all_matches, rows, MATCHES
Ms = dict(all_matches())
M = Ms["g17"]
con = rows(M["dir"], "db/contracts.csv")
sales = rows(M["dir"], "db/sales.csv")
rev = collections.defaultdict(collections.Counter)
for s in sales:
    rev[M["owner"][s["STORE_ID"]]][int(s["TICK"])] += float(s["REVENUE"])
pre = collections.defaultdict(collections.Counter)   # prepaid by submitted tick
canc = collections.defaultdict(lambda: collections.defaultdict(list))
for c in con:
    t = M["teams"][c["TEAM_ID"]]
    q, p, d = int(c["QUANTITY_PER_TICK"]), int(c["OFFERED_PRICE"]), int(c["DURATION_TICKS"])
    pre[t][int(c["SUBMITTED_TICK"])] += q * p * d
    if c["STATUS"] == "CANCELLED":
        canc[t][int(c["CANCELLED_TICK"])].append(c)
# residual with only prepaid(sub=t-1) and rev(t)
team = "Diana 2"
tb = M["tbt"][team]
for t in range(1, 16):
    resid = tb[t]["balance"] - tb[t - 1]["balance"] - rev[team][t] + pre[team][t - 1]
    if t == 1: resid = tb[1]["balance"] - 24940 - rev[team][1] + pre[team][0]
    cs = [(c["QUANTITY_PER_TICK"], c["OFFERED_PRICE"], c["DURATION_TICKS"], c["START_TICK"], c["END_TICK"], c["SUBMITTED_TICK"]) for c in canc[team].get(t, [])]
    cs1 = [(c["QUANTITY_PER_TICK"], c["OFFERED_PRICE"], c["DURATION_TICKS"], c["START_TICK"], c["END_TICK"], c["SUBMITTED_TICK"]) for c in canc[team].get(t - 1, [])]
    print(t, "resid", resid, "| cancelled at t:", cs[:4], "| at t-1:", cs1[:4])
