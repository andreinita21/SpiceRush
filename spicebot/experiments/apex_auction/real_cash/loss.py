import sys, json, statistics as st, math
sys.path.insert(0, "/tmp/claude-1000/s/884759033213/scratchpad/agentA")
from base import all_matches
from recon import recon
from ols import ols
Ms = dict(all_matches())
teams = json.load(open("/tmp/claude-1000/s/884759033213/scratchpad/agentA/curves.json"))
# add W at extra ticks (captured) for reference windows
def Wat(M, o, t):
    if t == 0: return float(o["cash0"])
    x = M["tbt"][o["team"]][t]; inv = 18 * x["stock"]
    return x["balance"] + inv + max(0.0, (x["score"] - x["balance"] - inv) / 0.8)
for t in teams:
    M = Ms[t["match"]]; o = [x for x in M["T"] if x["team"] == t["team"]][0]
    W = {k: Wat(M, o, k) for k in (0, 10, 30, 60, 100, 150, 300)}
    S = {k: (M["tbt"][o["team"]][k]["score"] if k else float(o["cash0"])) for k in (0, 10, 30, 60, 100, 150, 300)}
    t["W"] = W; t["S"] = S
    t["r61_150"] = (W[150] - W[60]) / 90.0           # own steady rate after tick 60 (credits per tick), haircut-free
    t["r101_300"] = (W[300] - W[100]) / 200.0
    t["r151_300"] = (W[300] - W[150]) / 150.0
    t["L60"] = 60 * t["r61_150"] - (W[60] - W[0])
    t["L100"] = 100 * t["r101_300"] - (W[100] - W[0])
    t["L60s"] = 60 * (S[150] - S[60]) / 90.0 - (S[60] - S[0])     # raw-score version
    t["L100s"] = 100 * (S[300] - S[100]) / 200.0 - (S[100] - S[0])
    t["eq60"] = t["L60"] / t["r61_150"] if t["r61_150"] > 0 else float("nan")     # loss in tick-equivalents
    t["eq100"] = t["L100"] / t["r101_300"] if t["r101_300"] > 0 else float("nan")
    t["grp"] = "poor" if t["cash0"] < 12000 else ("rich" if 60000 <= t["cash0"] <= 95000 else (">95k" if t["cash0"] > 95000 else "mid"))
json.dump(teams, open("/tmp/claude-1000/s/884759033213/scratchpad/agentA/curves2.json", "w"))
def show(g, name):
    print(f"\n{name}: match team cash0 cl0 | own rate/tick 61-150, 101-300 | L60 (W) L60 (raw score) eq60 | L100 (W) L100 (raw) eq100")
    for t in sorted(g, key=lambda t: (t["match"], t["rank"])):
        print(f"  {t['match']:3s} {t['team'][:14]:14s} r{t['rank']:<2d} {t['cash0']:7,d} {t['cl0']:4.0f} | {t['r61_150']:6.0f} {t['r101_300']:6.0f} | {t['L60']:8.0f} {t['L60s']:8.0f} {t['eq60']:5.1f} | {t['L100']:8.0f} {t['L100s']:8.0f} {t['eq100']:5.1f}")
    for key in ("L60", "L60s", "eq60", "L100", "L100s", "eq100", "cash0", "cl0", "r61_150", "r101_300"):
        v = [t[key] for t in g if not math.isnan(t[key])]
        print(f"   median {key}: {st.median(v):,.1f}  mean {st.mean(v):,.1f}  (n={len(v)})", end=";")
    print()
grp = lambda n: [t for t in teams if t["grp"] == n]
show(grp("poor"), "POOR")
show(grp("rich"), "RICH 60-95k")
show(grp(">95k"), ">95k")
g = grp("mid")
for key in ("L60", "eq60", "L100", "eq100", "cash0", "cl0", "r61_150"):
    v = [t[key] for t in g if not math.isnan(t[key])]
    print(f"MID median {key}: {st.median(v):,.1f} mean {st.mean(v):,.1f} (n={len(v)})", end="; ")
print()
