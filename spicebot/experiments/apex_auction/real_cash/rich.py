import sys, json, statistics as st, math, collections
sys.path.insert(0, "/tmp/claude-1000/s/884759033213/scratchpad/agentA")
from base import all_matches
from recon import recon
Ms = dict(all_matches())
RCs = {k: recon(M) for k, M in Ms.items()}
teams = json.load(open("/tmp/claude-1000/s/884759033213/scratchpad/agentA/curves2.json"))
def ledger(k, tm, cash0):
    RC = RCs[k]; B = {0: float(cash0)}; P = {}
    for t in range(0, 501):
        if t > 0: B[t] = P[t - 1] + RC["rev"][tm][t]
        P[t] = B[t] - RC["pre"][tm][t] + RC["ref"][tm][t + 1]
    return B, P
out = []
for t in teams:
    k, tm = t["match"], t["team"]; RC = RCs[k]; M = Ms[k]
    B, P = ledger(k, tm, t["cash0"])
    tb = M["tbt"][tm]
    cons = RC["con"][tm]
    def wavg(sel, key):
        x = [(c[key], c["q"] * c["d"]) for c in cons if sel(c)]
        return sum(a * w for a, w in x) / sum(w for a, w in x) if x else float("nan")
    early = lambda c: c["sub"] <= 1
    first30 = lambda c: c["sub"] <= 30
    pen60 = 0.25 * sum(RC["ref"][tm][u] for u in range(1, 62))
    pre60 = sum(RC["pre"][tm][u] for u in range(0, 61))
    queued30 = sum(c["q"] * c["p"] * c["d"] for c in cons if c["sub"] <= 30 and c["s"] is None)
    pre30 = sum(c["q"] * c["p"] * c["d"] for c in cons if c["sub"] <= 30)
    capmin = min((tb[u]["balance"], u) for u in tb if u >= 1)
    capmin100 = min((tb[u]["balance"], u) for u in tb if 1 <= u <= 100)
    t.update(spent01=(RC["pre"][tm][0] + RC["pre"][tm][1]) / t["cash0"], d01=wavg(early, "d"), p01=wavg(early, "p"), p30=wavg(first30, "p"), d30=wavg(first30, "d"),
             idle10=min(P[u] for u in range(0, 11)), idle30=min(P[u] for u in range(0, 31)), idle60=min(P[u] for u in range(0, 61)),
             avgP10=st.mean(P[u] for u in range(0, 11)), avgP30=st.mean(P[u] for u in range(0, 31)), avgP60=st.mean(P[u] for u in range(0, 61)),
             pen60=pen60, pen60c=pen60 / t["cl0"], qshare30=queued30 / pre30 if pre30 else float("nan"),
             Pmin=min((P[u], u) for u in range(0, 501)), Pmin100=min((P[u], u) for u in range(0, 101)), capmin=capmin, capmin100=capmin100,
             capn500=sum(1 for u in tb if 1 <= u <= 100 and tb[u]["balance"] < 500), Pn500=sum(1 for u in range(0, 101) if P[u] < 500),
             Pn500_all=sum(1 for u in range(0, 501) if P[u] < 500),
             zero_sales_2_60=sum(1 for u in range(max(2, t["first_sale"] or 2), 61) if RC["sold"][tm][u] == 0),
             zero_sales_after=sum(1 for u in range(t["first_sale"] or 2, 501) if RC["sold"][tm][u] == 0),
             fill_2_30=(sum(RC["sold"][tm][u] for u in range(2, 31)) / max(1, sum(RC["dem"][tm][u] for u in range(2, 31)))),
             fill_2_60=(sum(RC["sold"][tm][u] for u in range(2, 61)) / max(1, sum(RC["dem"][tm][u] for u in range(2, 61)))),
             lowfill=sum(1 for u in range(2, 61) if RC["dem"][tm][u] > 0 and RC["sold"][tm][u] < 0.5 * RC["dem"][tm][u]))
json.dump(teams, open("/tmp/claude-1000/s/884759033213/scratchpad/agentA/curves3.json", "w"))
G = lambda n: [t for t in teams if t["grp"] == n]
print("group medians: share of cash0 spent on contracts at ticks 0-1 | qty-weighted contract duration (ticks 0-1; 0-30) | offered price (0-1; 0-30) | min end-of-tick cash t0-10, t0-30, t0-60 | mean end-of-tick cash t0-10/0-30/0-60 | cancel penalties t0-60 (per customer) | share of prepaid going to never-started contracts (t0-30)")
for n in ("poor", "mid", "rich", ">95k"):
    g = G(n); m = lambda k: st.median(t[k] for t in g if not (isinstance(t[k], float) and math.isnan(t[k])))
    print(f" {n:5s} n={len(g):2d} spent01={m('spent01'):4.0%} | d01={m('d01'):4.1f} d30={m('d30'):4.1f} | p01={m('p01'):4.1f} p30={m('p30'):4.1f} | idle10={m('idle10'):7,.0f} idle30={m('idle30'):7,.0f} idle60={m('idle60'):7,.0f} | avgP {m('avgP10'):7,.0f} {m('avgP30'):7,.0f} {m('avgP60'):7,.0f} | pen60={m('pen60'):6,.0f} ({m('pen60c'):4.1f}/cust) | queued30={m('qshare30'):4.0%}")
print("\nRICH + >95k per team:")
for t in sorted(G("rich") + G(">95k"), key=lambda t: (t["match"], t["rank"])):
    print(f"  {t['match']:3s} {t['team'][:14]:14s} c0={t['cash0']:6,d} cl0={t['cl0']:3.0f} spent@t0-1={t['spent01']:4.0%} d01={t['d01']:4.1f} p01={t['p01']:4.1f} | min end-cash t0-10={t['idle10']:7,.0f} t0-30={t['idle30']:7,.0f} t0-60={t['idle60']:7,.0f} | mean end-cash t0-30={t['avgP30']:7,.0f} | pen60={t['pen60']:6,.0f} | first sale t{t['first_sale']} | queued30={t['qshare30']:4.0%}")
print("\nPOOR per team (item 5): lowest captured balance (tick) | lowest end-of-tick cash by ledger (tick) | ticks<500 in t1-100: captured / ledger | zero-sale ticks t2-60 | ticks with fill<50% (t2-60) | fill t2-30 | penalties t0-60 | queued share")
for t in sorted(G("poor"), key=lambda t: (t["match"], t["rank"])):
    print(f"  {t['match']:3s} {t['team'][:12]:12s} r{t['rank']:<2d} c0={t['cash0']:6,d} | capmin={t['capmin'][0]:6,.0f}@t{t['capmin'][1]:<3d} | ledger min={t['Pmin'][0]:6,.0f}@t{t['Pmin'][1]:<3d} | <500: cap {t['capn500']:2d} led {t['Pn500']:2d} (all ticks {t['Pn500_all']:3d}) | zero-sale {t['zero_sales_2_60']:2d} | lowfill {t['lowfill']:2d} | fill {t['fill_2_30']:4.0%} | pen60={t['pen60']:6,.0f} | q30={t['qshare30']:4.0%} | first sale t{t['first_sale']}")
print("\ncompare: same stats medians for mid group:")
g = G("mid"); m = lambda k: st.median(t[k] for t in g)
print("  mid: capn500", m("capn500"), "Pn500", m("Pn500"), "zero-sale", m("zero_sales_2_60"), "lowfill", m("lowfill"), "fill", round(m("fill_2_30"), 3))
for n in ("poor", "mid", "rich", ">95k"):
    g = G(n)
    print(f"  {n}: teams with any fill<50% ticks in t2-60: {sum(1 for t in g if t['lowfill'] > 0)}/{len(g)}; with >=5 zero-sale ticks t2-60: {sum(1 for t in g if t['zero_sales_2_60'] >= 5)}/{len(g)}; median fill t2-60 {st.median(t['fill_2_60'] for t in g):.3f}")
