import sys, json, re, statistics as st, math, collections, itertools
sys.path.insert(0, "/tmp/claude-1000/s/884759033213/scratchpad/agentA")
from ols import ols
teams = json.load(open("/tmp/claude-1000/s/884759033213/scratchpad/agentA/curves2.json"))
def family(n):
    n = n.strip()
    for p in ("Diana", "Ioan", "Stefan", "Byte M3 Pro", "Octabot", "Erikobot", "Wildcard"):
        if n.startswith(p): return p
    if n.startswith("Andrei") or n.startswith("Andreea"): return "Andrei"
    if re.fullmatch(r"Bot \d+", n): return "Bot"
    return n
for t in teams: t["fam"] = family(t["team"])
byf = collections.defaultdict(list)
for t in teams: byf[t["fam"]].append(t)
WIN = ["1-10", "11-30", "31-60", "61-150", "151-300", "301-500"]
print("family tables (kept teams): match name rank cash0 cl0 score (score-cash0)/cl0 | dW/cust/tick by window | units/cust t1-10, t11-30")
for f in sorted(byf, key=lambda f: -len(byf[f])):
    g = byf[f]
    if len(g) < 2 or len({t["match"] for t in g}) < 2: continue
    print(f"[{f}]")
    for t in sorted(g, key=lambda t: (t["match"], t["rank"])):
        w = t["win"]
        print(f"   {t['match']:3s} {t['team'][:16]:16s} r{t['rank']:<2d} c0={t['cash0']:6,d} cl0={t['cl0']:4.0f} score={t['score']:9,d} ppc={(t['score']-t['cash0'])/t['cl0']:6.0f} | " + " ".join(f"{w[k]['dW']:5.1f}" for k in WIN) + f" | u {w['1-10']['units']:.2f} {w['11-30']['units']:.2f} | e60/cust={(t['W']['60']-t['cash0'])/t['cl0']:5.0f} e100/cust={(t['W']['100']-t['cash0'])/t['cl0']:5.0f}")
# pairwise within-family differences
print("\nWithin-family pairs: dscore vs dcl0, dcash0")
def pairs(cond):
    out = []
    for f, g in byf.items():
        for a, b in itertools.combinations(g, 2):
            if cond(a, b): out.append((f, a, b))
    return out
same = pairs(lambda a, b: a["match"] == b["match"])
cross_same_name = pairs(lambda a, b: a["match"] != b["match"] and a["team"] == b["team"])
cross = pairs(lambda a, b: a["match"] != b["match"])
print("pairs: same match", len(same), "| cross-match same exact name", len(cross_same_name), "| cross-match any member", len(cross))
def regpairs(P, label, relscore=None):
    X = []; y = []
    for f, a, b in P:
        X.append([a["cl0"] - b["cl0"], a["cash0"] - b["cash0"]]); y.append(float((relscore(a) - relscore(b)) if relscore else (a["score"] - b["score"])))
    r = ols(X, y, ["pi", "omega"])
    print(f"   {label:58s} n_pairs={r['n']:3d} pi={r['beta']['pi']:7.0f} (se {r['se']['pi']:5.0f}) omega={r['beta']['omega']:6.2f} (se {r['se']['omega']:5.2f}) R2={r['r2']:.2f}  [pairs are not independent: SEs too small]")
regpairs(same, "same family, same match (no intercept)")
# cross-match: remove match effect first = score minus match median score of kept teams? use residual from match mean of score per cl0? -> use score - match intercept from pooled FE regression (a)
mi = {"g12": 97090, "g13": -109741, "g17": 41060, "g7": -55303}
regpairs(cross_same_name, "same exact name, different matches (score net of match intercept (a))", relscore=lambda t: t["score"] - mi[t["match"]])
regpairs(cross, "same family, different matches (score net of match intercept (a))", relscore=lambda t: t["score"] - mi[t["match"]])
print("\nsame-name cross-match pairs (later minus earlier): dcash0, dcl0, dscore, dscore - 4669*dcl0 (pooled pi), implied omega")
order = {"g7": 0, "g12": 1, "g13": 2, "g17": 3}
for f, a, b in sorted(cross_same_name, key=lambda x: (x[0], x[1]["team"], order[x[1]["match"]], order[x[2]["match"]])):
    if order[a["match"]] > order[b["match"]]: a, b = b, a
    dc, dl, ds = b["cash0"] - a["cash0"], b["cl0"] - a["cl0"], b["score"] - a["score"]
    resid = ds - 4669 * dl - (mi[b["match"]] - mi[a["match"]])
    print(f"   {a['team'][:14]:14s} {a['match']}->{b['match']}: dcash0={dc:+8,d} dcl0={dl:+6.0f} dscore={ds:+10,d} | resid after cl0 & match = {resid:+10,.0f} | per credit of dcash0 = {resid/dc if abs(dc) > 3000 else float('nan'):+6.1f}")
