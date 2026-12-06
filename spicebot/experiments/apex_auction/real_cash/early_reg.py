import sys, json, re, statistics as st, math, collections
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
for t in teams:
    t["fam"] = family(t["team"]); t["c"] = t["cash0"] / t["cl0"]
    t["e60c"] = (t["W"]["60"] - t["cash0"]) / t["cl0"]; t["e100c"] = (t["W"]["100"] - t["cash0"]) / t["cl0"]; t["e30c"] = (t["W"]["30"] - t["cash0"]) / t["cl0"]
    t["e10c"] = (t["W"]["10"] - t["cash0"]) / t["cl0"]
    t["s"] = t["r61_150"] / t["cl0"]; t["s2"] = t["r101_300"] / t["cl0"]
print("cash per customer c: poor", sorted(round(t["c"]) for t in teams if t["grp"] == "poor"), "| mid median", round(st.median(t["c"] for t in teams if t["grp"] == "mid")), "| rich", sorted(round(t["c"]) for t in teams if t["grp"] in ("rich", ">95k")))
fam_n = collections.Counter(t["fam"] for t in teams)
def run(sample, ykey, K, own=None, fam=False, label="", form="kink"):
    ms = sorted({t["match"] for t in sample})
    fams = sorted(f for f in {t["fam"] for t in sample} if sum(1 for t in sample if t["fam"] == f) >= 2) if fam else []
    X = []; names = [f"m_{m}" for m in ms]
    if form == "kink": names += ["g1", "g2"]
    elif form == "lin": names += ["g1"]
    elif form == "log": names += ["g1"]
    if own: names += ["own"]
    names += [f"f_{f}" for f in fams]
    for t in sample:
        row = [1.0 if t["match"] == m else 0.0 for m in ms]
        if form == "kink": row += [min(t["c"], K), max(t["c"] - K, 0.0)]
        elif form == "lin": row += [t["c"]]
        elif form == "log": row += [math.log(t["c"])]
        if own: row += [t[own]]
        row += [1.0 if t["fam"] == f else 0.0 for f in fams]
        X.append(row)
    r = ols(X, [t[ykey] for t in sample], names)
    b, s, h = r["beta"], r["se"], r["hc3"]
    g2 = f" | above K: {b['g2']:6.3f} (se {s['g2']:.3f}; hc3 {h['g2']:.3f})" if form == "kink" else ""
    ow = f" | own-rate coef {b['own']:5.1f} (se {s['own']:.1f})" if own else ""
    print(f"  {label:50s} n={r['n']:2d} k={r['k']:2d} | g1={b['g1']:7.3f} (se {s['g1']:.3f}; hc3 {h['g1']:.3f}){g2}{ow} | R2={r['r2']:.2f}")
    return r
full = teams
ex1 = [t for t in teams if not (t["match"] == "g7" and t["team"] == "Stefan 2")]
ex2 = [t for t in ex1 if not (t["match"] == "g7" and t["team"] == "Octabot")]
for ykey, own in (("e10c", "s"), ("e30c", "s"), ("e60c", "s"), ("e100c", "s2")):
    print(f"\n== dependent: {ykey} (haircut-free gain per customer by that tick); regressor: cash0 per customer")
    for nm, smp in (("excl. g7 Stefan 2", ex1), ("excl. g7 Stefan 2 & Octabot", ex2)):
        for K in (30, 45, 60):
            run(smp, ykey, K, label=f"{nm}; kink K={K}")
            run(smp, ykey, K, own=own, label=f"{nm}; kink K={K} + own later rate")
            run(smp, ykey, K, own=own, fam=True, label=f"{nm}; kink K={K} + own rate + family FE")
        run(smp, ykey, 0, own=own, form="lin", label=f"{nm}; linear + own rate")
        run(smp, ykey, 0, own=own, form="log", label=f"{nm}; log(c) + own rate")
        run(smp, ykey, 0, own=own, fam=True, form="log", label=f"{nm}; log(c) + own rate + family FE")
