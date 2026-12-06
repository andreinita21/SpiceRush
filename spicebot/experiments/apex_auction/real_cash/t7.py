import sys, collections, math
sys.path.insert(0, "/tmp/claude-1000/s/884759033213/scratchpad/agentA")
from base import all_matches, rows
Ms = dict(all_matches())
def recon(M):
    """Return per team: rev[t], pre[t], refund_at[t] (credited at tick t), R(t) remaining prepaid value at snapshot t (from contracts)."""
    con = rows(M["dir"], "db/contracts.csv")
    sales = rows(M["dir"], "db/sales.csv")
    rev = collections.defaultdict(collections.Counter); sold = collections.defaultdict(collections.Counter); dem = collections.defaultdict(collections.Counter)
    for s in sales:
        o = M["owner"][s["STORE_ID"]]
        rev[o][int(s["TICK"])] += float(s["REVENUE"]); sold[o][int(s["TICK"])] += int(s["ITEMS_SOLD"]); dem[o][int(s["TICK"])] += int(s["ITEMS_DEMANDED"])
    pre = collections.defaultdict(collections.Counter); ref = collections.defaultdict(collections.Counter)
    bycon = collections.defaultdict(list)
    for c in con:
        t = M["teams"][c["TEAM_ID"]]
        q, p, d = int(c["QUANTITY_PER_TICK"]), int(c["OFFERED_PRICE"]), int(c["DURATION_TICKS"])
        sub = int(c["SUBMITTED_TICK"]); s = int(c["START_TICK"]) if c["START_TICK"] else None
        cn = int(c["CANCELLED_TICK"]) if c["CANCELLED_TICK"] else None
        pre[t][sub] += q * p * d
        if cn is not None:
            rem = d if s is None else max(0, min(d, d - (cn - s)))
            ref[t][cn + 1] += 0.8 * q * p * rem
        bycon[t].append((q, p, d, sub, s, cn))
    return rev, sold, dem, pre, ref, bycon
def Rval(cons, t):
    tot = 0.0
    for q, p, d, sub, s, cn in cons:
        if sub >= t: continue            # not yet reflected in snapshot t
        if cn is not None and cn < t: continue   # cancelled and refunded by snapshot t
        rem = d if (s is None or s > t) else max(0, min(d, d - (t - s)))
        tot += q * p * rem
    return tot
M = Ms["g17"]
rev, sold, dem, pre, ref, bycon = recon(M)
errs = []; nbad = 0; n = 0
for o in M["T"]:
    if not o["stores"]: continue
    tb = M["tbt"][o["team"]]
    for t in range(1, 501):
        sc = tb[t]["balance"] + 18 * tb[t]["stock"] + 0.8 * Rval(bycon[o["team"]], t)
        e = tb[t]["score"] - sc
        n += 1
        if abs(e) > 1.5: nbad += 1; errs.append((abs(e), o["team"], t, e))
errs.sort(reverse=True)
print("g17 score reconstruction: n", n, "bad(>1.5)", nbad, "worst:", [(round(a), tm, t) for a, tm, t, e in errs[:8]])
# balance one-step reconstruction error
errs = []
for o in M["T"]:
    if not o["stores"]: continue
    tb = M["tbt"][o["team"]]; tm = o["team"]
    for t in range(1, 501):
        prev = o["cash0"] if t == 1 else tb[t - 1]["balance"]
        e = tb[t]["balance"] - (prev + rev[tm][t] - pre[tm][t - 1] + ref[tm][t])
        if abs(e) > 1.0: errs.append((abs(e), tm, t, round(e, 1)))
errs.sort(reverse=True)
print("g17 balance one-step: bad", len(errs), "worst:", errs[:10])

def Rval2(cons, t, dlt, sub_incl, cn_rule, qrule):
    tot = 0.0
    for q, p, d, sub, s, cn in cons:
        if (sub >= t) if not sub_incl else (sub > t): continue
        if cn is not None and ((cn < t) if cn_rule == "lt" else (cn <= t)): continue
        if s is None or s > t:
            rem = d if qrule == "d" else 0
        else:
            rem = max(0, min(d, d - (t - s) + dlt))
        tot += q * p * rem
    return tot
import itertools
res = []
for dlt, sub_incl, cn_rule, qrule in itertools.product((-1, 0, 1), (False, True), ("lt", "le"), ("d", "0")):
    nb = 0; tot = 0.0; n = 0
    for o in M["T"]:
        if not o["stores"]: continue
        tb = M["tbt"][o["team"]]
        for t in range(1, 500, 3):
            sc = tb[t]["balance"] + 18 * tb[t]["stock"] + 0.8 * Rval2(bycon[o["team"]], t, dlt, sub_incl, cn_rule, qrule)
            e = tb[t]["score"] - sc; n += 1; nb += abs(e) > 1.5; tot += abs(e)
    res.append((nb / n, tot / n, dlt, sub_incl, cn_rule, qrule))
res.sort()
for r in res[:6]: print(r)
