"""Reconstruction helpers: revenue/sold/demand per team per tick (complete, from db/sales.csv), prepaid and refunds per tick
(from db/contracts.csv), balance at uncaptured ticks via the accounting identity
   balance(t) = balance(t-1) + revenue(t) - prepaid(submitted at t-1) + refunds(cancelled at t-1)."""
import collections
import sys
sys.path.insert(0, "/tmp/claude-1000/s/884759033213/scratchpad/agentA")
from base import rows


def recon(M):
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
        bycon[t].append(dict(q=q, p=p, d=d, sub=sub, s=s, cn=cn, store=c["STORE_ID"], sup=c["SUPPLIER_ID"], status=c["STATUS"]))
    return dict(rev=rev, sold=sold, dem=dem, pre=pre, ref=ref, con=bycon)


def full_balance(M, RC, o):
    """Balance for every tick 0..500: captured where available (tick 0 := cash0 = 100000 - auction spend), else by identity."""
    tm = o["team"]; tb = M["tbt"][tm]
    bal = {0: float(o["cash0"])}; src = {0: "cash0"}
    for t in range(1, 501):
        if t in tb:
            bal[t] = tb[t]["balance"]; src[t] = "cap"
        else:
            bal[t] = bal[t - 1] + RC["rev"][tm][t] - RC["pre"][tm][t - 1] + RC["ref"][tm][t]; src[t] = "rec"
    return bal, src


def R_at(cons, t):
    tot = 0.0
    for c in cons:
        if c["sub"] >= t: continue
        if c["cn"] is not None and c["cn"] < t: continue
        rem = c["d"] if (c["s"] is None or c["s"] > t) else max(0, min(c["d"], c["d"] - (t - c["s"])))
        tot += c["q"] * c["p"] * rem
    return tot


def score2(M, RC, o):
    """Reconstructed score at tick 2: balance(2) + 18*stock(2) + 0.8*R(2); stock(2) = deliveries at tick 2 (contracts started at tick 1) - sold(2)."""
    tm = o["team"]
    bal, _ = full_balance(M, RC, o)
    deliv = sum(c["q"] for c in RC["con"][tm] if c["s"] is not None and c["s"] <= 1 and (c["cn"] is None or c["cn"] >= 1))
    stock = max(0, deliv - RC["sold"][tm][2])
    return bal[2] + 18 * stock + 0.8 * R_at(RC["con"][tm], 2), bal[2], stock
