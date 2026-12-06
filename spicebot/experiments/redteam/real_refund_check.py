# ruff: noqa  (one-off analysis of a practice-match export: python3 -I real_refund_check.py <export dir> [team names])
"""What does cancelling a QUEUED contract refund on the real server? Reconstruct it from the balance."""
import csv, sys
from collections import defaultdict
from pathlib import Path
root = Path(sys.argv[1]); team = sys.argv[2]
def rows(name):
    with open(root / name, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))
teams = {r["ID"]: r["NAME"] for r in rows("db/teams.csv")}
tb = {int(r["tick"]): r for r in rows("teams_by_tick.csv") if r["team"] == team}
sub = defaultdict(int); ref_active = defaultdict(float); qfull = defaultdict(int); nq = defaultdict(int)
for c in rows("db/contracts.csv"):
    if teams[c["TEAM_ID"]] != team: continue
    q, p, d = int(c["QUANTITY_PER_TICK"]), int(c["OFFERED_PRICE"]), int(c["DURATION_TICKS"])
    sub[int(c["SUBMITTED_TICK"])] += q * p * d
    if c["STATUS"] == "CANCELLED":
        t = int(c["CANCELLED_TICK"])
        if c["START_TICK"]:
            rem = max(0, d - (t - int(c["START_TICK"])))
            cost = q * p * rem
            ref_active[t] += cost - (cost // 100 * 20 + cost % 100 * 20 // 100)
        else:
            qfull[t] += q * p * d; nq[t] += 1
print("tick: balance change, revenue, submitted, refunds of active contracts -> what is left for the queued cancels, as a share of their full value")
shares = []
for t in sorted(qfull):
    for shift in (0,):
        if t + 1 not in tb or t not in tb: continue
        dbal = float(tb[t + 1]["balance"]) - float(tb[t]["balance"])
        drev = float(tb[t + 1]["total_revenue"]) - float(tb[t]["total_revenue"])
        left = dbal - drev + sub[t] - ref_active[t]
        share = left / qfull[t]
        shares.append(share)
        if len(shares) <= 12:
            print(f"  t{t}: dbal {dbal:9.0f} rev {drev:8.0f} submitted {sub[t]:8d} active refunds {ref_active[t]:9.0f} -> left {left:9.0f} of {qfull[t]} ({nq[t]} queued cancels): {share:.3f}")
shares.sort()
print(f"{team}: {len(shares)} ticks with queued cancels; share refunded: median {shares[len(shares)//2]:.3f}, 10th {shares[len(shares)//10]:.3f}, 90th {shares[9*len(shares)//10]:.3f}")
