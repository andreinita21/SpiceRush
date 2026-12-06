import sys, collections
sys.path.insert(0, "/tmp/claude-1000/s/884759033213/scratchpad/agentA")
from base import all_matches
from recon import recon
Ms = dict(all_matches())
def ledger(M, RC, o):
    tm = o["team"]
    B = {0: float(o["cash0"])}; P = {}
    for t in range(0, 501):
        if t > 0:
            B[t] = P[t - 1] + RC["rev"][tm][t] + RC["ref"][tm][t]      # refunds of cancels at t-1 credited by t
        P[t] = B[t] - RC["pre"][tm][t]
    return B, P
for k in ("g7", "g12", "g13", "g17"):
    M = Ms[k]; RC = recon(M)
    cls = collections.Counter(); worst = []
    for o in M["T"]:
        if not o["stores"]: continue
        tm = o["team"]; tb = M["tbt"][tm]; B, P = ledger(M, RC, o)
        for t in sorted(tb):
            if t == 0: continue
            cap = tb[t]["balance"]
            refnext = RC["ref"][tm][t + 1]     # refunds for cancels at t (if credited immediately)
            if abs(cap - B[t]) <= 60: cls["pre"] += 1
            elif abs(cap - P[t]) <= 60: cls["post(no refund yet)"] += 1
            elif abs(cap - (P[t] + refnext)) <= 60: cls["post+refund"] += 1
            elif abs(cap - (B[t] + refnext)) <= 60: cls["pre+refund"] += 1
            elif min(P[t], B[t]) - 60 <= cap <= max(B[t], P[t] + refnext, B[t] + refnext) + 60: cls["partial(between)"] += 1
            else:
                cls["unexplained"] += 1; worst.append((round(abs(cap - B[t])), tm, t, cap, round(B[t]), round(P[t]), round(refnext)))
    worst.sort(reverse=True)
    print(k, dict(cls), "worst unexplained:", worst[:4])
