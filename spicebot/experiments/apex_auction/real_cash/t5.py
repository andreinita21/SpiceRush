import sys, collections, math, itertools
sys.path.insert(0, "/tmp/claude-1000/s/884759033213/scratchpad/agentA")
from base import all_matches, rows, MATCHES
Ms = dict(all_matches())
M = Ms["g17"]
con = rows(M["dir"], "db/contracts.csv")
sales = rows(M["dir"], "db/sales.csv")
rev = collections.defaultdict(collections.Counter)
for s in sales:
    rev[M["owner"][s["STORE_ID"]]][int(s["TICK"])] += float(s["REVENUE"])
pre = collections.defaultdict(collections.Counter)
canc = collections.defaultdict(lambda: collections.defaultdict(list))
for c in con:
    t = M["teams"][c["TEAM_ID"]]
    q, p, d = int(c["QUANTITY_PER_TICK"]), int(c["OFFERED_PRICE"]), int(c["DURATION_TICKS"])
    pre[t][int(c["SUBMITTED_TICK"])] += q * p * d
    if c["STATUS"] == "CANCELLED":
        canc[t][int(c["CANCELLED_TICK"])].append(c)
def rules():
    for started_rem in ("end-canc", "end-canc+1", "end-canc-1", "d-(canc-start)", "d-(canc-start)-1", "d-(canc-start)+1"):
        for queued_rem in ("d", "end-canc", "end-canc+1", "end-canc-1"):
            for rounding in ("floor_each", "round_each", "float"):
                yield started_rem, queued_rem, rounding
def rem(rule, c):
    d = int(c["DURATION_TICKS"]); end = int(c["END_TICK"]); cn = int(c["CANCELLED_TICK"])
    st = int(c["START_TICK"]) if c["START_TICK"] else None
    v = {"end-canc": end - cn, "end-canc+1": end - cn + 1, "end-canc-1": end - cn - 1, "d": d,
         "d-(canc-start)": d - (cn - st) if st is not None else None, "d-(canc-start)-1": d - (cn - st) - 1 if st is not None else None,
         "d-(canc-start)+1": d - (cn - st) + 1 if st is not None else None}[rule]
    return max(0, min(d, v))
best = []
for sr, qr, rd in rules():
    ok = tot = 0; abs_err = 0.0
    for o in M["T"]:
        team = o["team"]; tb = M["tbt"][team]
        if o["stores"] == 0: continue
        for t in range(1, 501):
            prev = o["cash0"] if t == 1 else tb[t - 1]["balance"]
            ref = 0.0
            for c in canc[team].get(t - 1, []):
                q, p = int(c["QUANTITY_PER_TICK"]), int(c["OFFERED_PRICE"])
                r = rem(sr if c["START_TICK"] else qr, c)
                x = 0.8 * q * p * r
                ref += math.floor(x + 1e-9) if rd == "floor_each" else (round(x) if rd == "round_each" else x)
            resid = tb[t]["balance"] - prev - rev[team][t] + pre[team][t - 1] - ref
            tot += 1; ok += abs(resid) < 1.0; abs_err += abs(resid)
    best.append((ok / tot, -abs_err, sr, qr, rd, tot))
best.sort(reverse=True)
for b in best[:8]: print(b)
