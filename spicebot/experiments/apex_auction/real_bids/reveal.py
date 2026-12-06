"""Could the price of a top store be read from what rivals had already shown? Revealed willingness = a team's highest
accepted bid on any earlier top store of the match, capped by its cash now, for teams that still have a free slot."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *
import statistics as st

ms = load_all()
res = []
for m in ms:
    shown = {}  # team -> highest accepted bid on an earlier top store
    line = []
    for r in m.rounds:
        sid = r["store"]
        if m.cls[sid] == "top":
            pot = sorted(((min(r["cash"][t], v), t) for t, v in shown.items() if r["slots"][t] > 0), reverse=True)
            p1 = pot[0] if pot else (0, None)
            p2 = pot[1] if len(pot) > 1 else (0, None)
            hungry50 = sum(1 for v, t in pot if v >= 50000)
            new = shown.get(r["winner"], 0) < 25000
            res.append({"m": m.key, "n": r["n"], "p1": p1[0], "p2": p2[0], "price": r["price"], "new": new, "hungry50": hungry50,
                        "winner": r["winner"], "first": not shown})
            line.append(f"r{r['n']}: shown {p1[0]//1000}k({short(p1[1] or '-')})/{p2[0]//1000}k h50={hungry50} -> {r['price']//1000}k {short(r['winner'])}{'*' if new else ''}")
            for t, tm, a, _ in r["bids"]:
                shown[tm] = max(shown.get(tm, 0), a)
    print(f"{m.key}: " + " | ".join(line))
sel = [x for x in res if not x["first"]]
print(f"top rounds after the first of each match: {len(sel)}")
print(f"  winner had shown under 25k on earlier top stores (newcomer, marked *): {sum(1 for x in sel if x['new'])}/{len(sel)}")
print(f"  price above the highest shown willingness: {sum(1 for x in sel if x['price'] > x['p1'])}/{len(sel)}; above the second highest: {sum(1 for x in sel if x['price'] > x['p2'])}/{len(sel)}")
ratio = [x["price"] / x["p2"] for x in sel if x["p2"] > 0]
print(f"  price / second-highest shown (n={len(ratio)}): q10 {quantile(ratio,.1):.2f} q25 {quantile(ratio,.25):.2f} med {quantile(ratio,.5):.2f} q75 {quantile(ratio,.75):.2f} q90 {quantile(ratio,.9):.2f}")
ratio1 = [x["price"] / x["p1"] for x in sel if x["p1"] > 0]
print(f"  price / highest shown (n={len(ratio1)}): q10 {quantile(ratio1,.1):.2f} q25 {quantile(ratio1,.25):.2f} med {quantile(ratio1,.5):.2f} q75 {quantile(ratio1,.75):.2f} q90 {quantile(ratio1,.9):.2f}")
for lab, lo, hi in (("h50>=4", 4, 99), ("h50 2-3", 2, 3), ("h50 0-1", 0, 1)):
    s2 = [x for x in sel if lo <= x["hungry50"] <= hi]
    if s2:
        print(f"  teams with a slot that had shown >=50k: {lab}: n {len(s2)} prices {sorted(x['price'] for x in s2)} median {st.median([x['price'] for x in s2]):.0f}")
