import sys
sys.path.insert(0, "/tmp/claude-1000/s/884759033213/scratchpad/agentA")
from base import all_matches
from recon import recon, full_balance, score2
Ms = dict(all_matches())
for k in ("g13", "g17"):
    M = Ms[k]; RC = recon(M)
    worst = []
    for o in M["T"]:
        if not o["stores"]: continue
        s2, b2, st2 = score2(M, RC, o)
        act = M["tbt"][o["team"]][2]
        worst.append((abs(s2 - act["score"]), o["team"], round(s2), act["score"], st2, act["stock"], b2, act["balance"]))
    worst.sort(reverse=True)
    print(k, "score(2) reconstruction worst 5:", worst[:5])
# verify balance reconstruction chain in g7/g12/g13: at captured tick after a missing one, compare identity-predicted to captured
for k in ("g7", "g12", "g13"):
    M = Ms[k]; RC = recon(M)
    errs = []; n = 0
    for o in M["T"]:
        if not o["stores"]: continue
        tm = o["team"]; tb = M["tbt"][tm]; bal, src = full_balance(M, RC, o)
        for t in range(2, 501):
            if src[t] == "cap" and src[t - 1] == "rec":
                pred = bal[t - 1] + RC["rev"][tm][t] - RC["pre"][tm][t - 1] + RC["ref"][tm][t]
                n += 1; errs.append((abs(pred - bal[t]), tm, t, round(pred - bal[t], 1)))
        # also all captured consecutive ticks
    errs.sort(reverse=True)
    print(k, "chain checks", n, "n>10:", sum(1 for e in errs if e[0] > 10), "worst:", errs[:6])
    errs = []; n = 0
    for o in M["T"]:
        if not o["stores"]: continue
        tm = o["team"]; tb = M["tbt"][tm]
        for t in range(2, 501):
            if t in tb and (t - 1) in tb:
                pred = tb[t - 1]["balance"] + RC["rev"][tm][t] - RC["pre"][tm][t - 1] + RC["ref"][tm][t]
                n += 1
                if abs(pred - tb[t]["balance"]) > 10: errs.append((abs(pred - tb[t]["balance"]), tm, t, round(pred - tb[t]["balance"], 1)))
    errs.sort(reverse=True)
    print(k, "  captured consecutive pairs", n, "n>10:", len(errs), "worst:", errs[:8])
