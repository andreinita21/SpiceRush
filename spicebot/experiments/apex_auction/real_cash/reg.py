import sys, collections, math, re, statistics as st
sys.path.insert(0, "/tmp/claude-1000/s/884759033213/scratchpad/agentA")
from base import all_matches
from ols import ols

def family(name):
    n = name.strip()
    if n.startswith("Diana"): return "Diana"
    if n.startswith("Andrei") or n.startswith("Andreea"): return "Andrei"
    if n.startswith("Ioan"): return "Ioan"
    if n.startswith("Stefan"): return "Stefan"
    if n.startswith("Byte M3 Pro"): return "Byte M3 Pro"
    if n.startswith("Octabot"): return "Octabot"
    if n.startswith("Erikobot"): return "Erikobot"
    if n.startswith("Wildcard"): return "Wildcard"
    if re.fullmatch(r"Bot \d+", n): return "Bot"
    return n   # Echipa 13, Echipa 14, Sniper, Rival Leader, Q Jumper, House teams, Greek letters: exact name

Ms = all_matches()
obs = []
dropped = []
for k, M in Ms:
    for o in M["T"]:
        r = dict(match=k, team=o["team"], fam=family(o["team"]), score=o["score"], cl0=o["cl0"], cash0=o["cash0"], stores=o["stores"], rank=o["rank"])
        if o["stores"] >= 1 and o["score"] > 300000: obs.append(r)
        else: dropped.append(r)
print("DROPPED:", "; ".join(f"{d['match']} {d['team']} (stores {d['stores']}, score {d['score']:,}, cash0 {d['cash0']:,}, cl0 {d['cl0']:.0f})" for d in dropped))
print("n kept:", len(obs), collections.Counter(o["match"] for o in obs))
fam_matches = collections.defaultdict(set); fam_n = collections.Counter()
for o in obs:
    fam_matches[o["fam"]].add(o["match"]); fam_n[o["fam"]] += 1
multi = sorted(f for f in fam_matches if len(fam_matches[f]) >= 2)
print("families in >=2 matches (kept obs):", [(f, fam_n[f], sorted(fam_matches[f])) for f in multi])
single = sorted(f for f in fam_matches if len(fam_matches[f]) < 2)
print("single-match names (reference group):", [(f, fam_n[f]) for f in single])

def run(sample, match_fe, fams=None, extra=None, label=""):
    ms = sorted({o["match"] for o in sample})
    names = []; X = []
    for o in sample:
        row = []
        if match_fe and len(ms) > 1:
            row += [1.0 if o["match"] == m else 0.0 for m in ms]
        else:
            row += [1.0]
        row += [o["cl0"], o["cash0"]]
        if fams:
            row += [1.0 if o["fam"] == f else 0.0 for f in fams]
        if extra:
            row += [e(o) for e in extra[1]]
        X.append(row)
    names = ([f"m_{m}" for m in ms] if match_fe and len(ms) > 1 else ["a"]) + ["pi", "omega"] + ([f"f_{f}" for f in fams] if fams else []) + (extra[0] if extra else [])
    y = [float(o["score"]) for o in sample]
    r = ols(X, y, names)
    b, s, h, h3 = r["beta"], r["se"], r["hc1"], r["hc3"]
    print(f"{label:44s} n={r['n']:2d} k={r['k']:2d} | pi={b['pi']:7.0f} (se {s['pi']:5.0f}; hc1 {h['pi']:5.0f}; hc3 {h3['pi']:5.0f}) | omega={b['omega']:6.2f} (se {s['omega']:5.2f}; hc1 {h['omega']:5.2f}; hc3 {h3['omega']:5.2f}) | R2={r['r2']:.3f} s={r['s']:9,.0f} orth={r['orth']:.1e}")
    return r

print("\n(a) score ~ a + pi*cl0 + omega*cash0")
for k, M in Ms:
    run([o for o in obs if o["match"] == k], False, label=f"(a) {k}")
ra = run(obs, True, label="(a) pooled, match intercepts")
print("   match intercepts:", {k: round(v) for k, v in ra["beta"].items() if k.startswith("m_")})
print("\n(b) + family intercepts (families present in >=2 matches)")
rb = run(obs, True, fams=multi, label="(b) pooled, match + family intercepts")
print("   family intercepts (vs single-match names):", {k[2:]: (round(v), round(rb["se"][k])) for k, v in rb["beta"].items() if k.startswith("f_")})
# per match with family dummies is not possible generally; variants:
multi2 = sorted(f for f in fam_n if fam_n[f] >= 2)
rb2 = run(obs, True, fams=multi2, label="(b2) match + every family with >=2 obs")
print("   families:", multi2)
# (c) family x match intercepts for families with >=2 members in a match (pure within family-match)
fm = collections.Counter((o["fam"], o["match"]) for o in obs)
obs_c = [dict(o, fam=(o["fam"] + "@" + o["match"])) for o in obs if fm[(o["fam"], o["match"])] >= 2]
fams_c = sorted({o["fam"] for o in obs_c})
Xc = [[1.0 if o["fam"] == f else 0.0 for f in fams_c] + [o["cl0"], o["cash0"]] for o in obs_c]
rc = ols(Xc, [float(o["score"]) for o in obs_c], [f"g_{f}" for f in fams_c] + ["pi", "omega"])
print(f"(c) within family-in-same-match only        n={rc['n']} k={rc['k']} | pi={rc['beta']['pi']:.0f} (se {rc['se']['pi']:.0f}; hc3 {rc['hc3']['pi']:.0f}) | omega={rc['beta']['omega']:.2f} (se {rc['se']['omega']:.2f}; hc3 {rc['hc3']['omega']:.2f}) | groups {fams_c}")
# correlations
def corr(a, b):
    ma, mb = st.mean(a), st.mean(b)
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / math.sqrt(sum((x - ma) ** 2 for x in a) * sum((y - mb) ** 2 for y in b))
for k, M in Ms:
    s = [o for o in obs if o["match"] == k]
    print(f"   {k}: corr(cl0,cash0)={corr([o['cl0'] for o in s], [o['cash0'] for o in s]):+.2f} corr(score,cl0)={corr([o['score'] for o in s], [o['cl0'] for o in s]):+.2f} corr(score,cash0)={corr([o['score'] for o in s], [o['cash0'] for o in s]):+.2f}")
import json
json.dump(dict(obs=obs, dropped=dropped), open("/tmp/claude-1000/s/884759033213/scratchpad/agentA/obs.json", "w"))
