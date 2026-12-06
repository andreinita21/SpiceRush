import sys, collections, json, statistics as st
sys.path.insert(0, "/tmp/claude-1000/s/884759033213/scratchpad/agentA")
from base import all_matches
from recon import recon, score2, full_balance
Ms = dict(all_matches())
RCs = {k: recon(M) for k, M in Ms.items()}
TICKS = [0, 1, 2, 5, 10, 20, 30, 40, 60, 100, 150, 200, 300, 500]
WIN = [(1, 10), (11, 30), (31, 60), (61, 150), (151, 300), (301, 500)]
teams = []
for k, M in Ms.items():
    RC = RCs[k]
    for o in M["T"]:
        if o["stores"] < 1 or o["score"] <= 300000: continue
        tm = o["team"]; tb = M["tbt"][tm]
        bal, src = full_balance(M, RC, o)
        ser = {}
        for t in TICKS:
            if t == 0:
                ser[t] = dict(bal=float(o["cash0"]), score=float(o["cash0"]), W=float(o["cash0"]), stock=0, note="cash0")
            elif t in tb:
                x = tb[t]; inv = 18 * x["stock"]
                R = max(0.0, (x["score"] - x["balance"] - inv) / 0.8)
                ser[t] = dict(bal=x["balance"], score=x["score"], W=x["balance"] + inv + R, stock=x["stock"], note="cap")
            else:
                s2, b2, st2 = score2(M, RC, o)
                assert t == 2
                R = max(0.0, (s2 - b2 - 18 * st2) / 0.8)
                ser[t] = dict(bal=b2, score=s2, W=b2 + 18 * st2 + R, stock=st2, note="rec")
        # final: W at 500 := final score (haircut on leftover contracts is real at the end)
        ser[500]["Wraw"] = ser[500]["W"]; ser[500]["W"] = float(o["score"])
        first_sale = min((t for t in range(1, 501) if RC["sold"][tm][t] > 0), default=None)
        first_con = min((c["sub"] for c in RC["con"][tm]), default=None)
        w = {}
        for a, b in WIN:
            n = b - a + 1
            sold = sum(RC["sold"][tm][t] for t in range(a, b + 1)); rev = sum(RC["rev"][tm][t] for t in range(a, b + 1))
            w[f"{a}-{b}"] = dict(ds=(ser[b]["score"] - ser[a - 1]["score"]) / n / o["cl0"], dW=(ser[b]["W"] - ser[a - 1]["W"]) / n / o["cl0"],
                                 units=sold / n / o["cl0"], price=rev / sold if sold else 0.0, rev=rev / n / o["cl0"])
        teams.append(dict(match=k, team=tm, rank=o["rank"], score=o["score"], cash0=o["cash0"], cl0=o["cl0"], stores=o["stores"], ser=ser, win=w,
                          first_sale=first_sale, first_con=first_con))
json.dump(teams, open("/tmp/claude-1000/s/884759033213/scratchpad/agentA/curves.json", "w"))
poor = [t for t in teams if t["cash0"] < 12000]
rich = [t for t in teams if 60000 <= t["cash0"] <= 95000]
vrich = [t for t in teams if t["cash0"] > 95000]
mid = [t for t in teams if 12000 <= t["cash0"] < 60000]
print("poor n=%d:" % len(poor), "; ".join(f"{t['match']} {t['team']} {t['cash0']:,} r{t['rank']}" for t in poor))
print("rich n=%d:" % len(rich), "; ".join(f"{t['match']} {t['team']} {t['cash0']:,} r{t['rank']}" for t in rich))
print(">95k n=%d:" % len(vrich), "; ".join(f"{t['match']} {t['team']} {t['cash0']:,} r{t['rank']}" for t in vrich))
print("mid n=%d" % len(mid))
def med(g, f): return st.median(f(t) for t in g)
print("\nMEDIANS at ticks     " + " ".join(f"{t:>8d}" for t in TICKS))
for name, g in (("poor", poor), ("rich", rich), (">95k", vrich), ("mid", mid)):
    for key in ("bal", "score", "W"):
        print(f"{name:5s} {key:5s} n={len(g):2d}   " + " ".join(f"{med(g, lambda t: t['ser'][tk][key]):8.0f}" for tk in TICKS))
print("\nper-customer per-tick by window (median over group): raw score gain | haircut-free W gain | revenue | units | avg price")
for name, g in (("poor", poor), ("rich", rich), (">95k", vrich), ("mid", mid), ("all", teams)):
    for key in ("ds", "dW", "rev", "units", "price"):
        print(f"{name:5s} {key:5s} n={len(g):2d}  " + " ".join(f"{a}-{b}: {med(g, lambda t: t['win'][f'{a}-{b}'][key]):6.2f}" for a, b in WIN))
print("\nfirst sale tick / first contract tick:")
for name, g in (("poor", poor), ("rich", rich), (">95k", vrich)):
    print(name, sorted((t["first_sale"], t["first_con"], t["match"], t["team"][:12]) for t in g))
