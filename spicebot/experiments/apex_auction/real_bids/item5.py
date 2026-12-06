"""Item 5 details: view at -0.45 s vs final rival high; variant without the Byte M3 Pro teams; margins that would have covered the gap."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *
import statistics as st

ms = load_all()
LOOK, ARRIVE = 0.45, 0.12

def run(label, excl):
    rows = []
    for m in ms:
        for r in m.rounds:
            bids = [b for b in r["bids"] if not b[1].startswith(excl)] if excl else r["bids"]
            if not bids:
                continue
            vis = max((a for t, _, a, _ in bids if t <= r["end"] - LOOK), default=0)
            fin = max(a for _, _, a, _ in bids)
            l12 = any(t > r["end"] - ARRIVE for t, _, _, _ in bids)
            l12up = max((a for t, _, a, _ in bids if t > r["end"] - ARRIVE), default=0)
            pre12 = max((a for t, _, a, _ in bids if t <= r["end"] - ARRIVE), default=0)
            rows.append({"m": m.key, "n": r["n"], "vis": vis, "fin": fin, "cls": m.cls[r["store"]], "l12": l12, "pre12": pre12, "l12up": l12up})
    for cls in ("all", "top", "rest"):
        sel = [x for x in rows if cls == "all" or x["cls"] == cls]
        mv = [x for x in sel if x["fin"] > x["vis"]]
        g = [x["fin"] - x["vis"] for x in mv]
        rel = [(x["fin"] - x["vis"]) / x["vis"] for x in mv if x["vis"] > 0]
        cover = lambda mg: sum(1 for x in sel if x["vis"] > 0 and x["fin"] < x["vis"] * (1 + mg)) + sum(1 for x in sel if x["vis"] == 0 and x["fin"] == 0)
        print(f"{label} {cls}: rounds {len(sel)}; final > view in {len(mv)} ({100*len(mv)/len(sel):.0f}%), view was 0 in {sum(1 for x in mv if x['vis']==0)} of them; "
              f"gap abs q25/50/75/90/max {quantile(g,.25):.0f}/{quantile(g,.5):.0f}/{quantile(g,.75):.0f}/{quantile(g,.9):.0f}/{max(g)}; "
              f"rel(view>0,n={len(rel)}) q25/50/75/90 {100*quantile(rel,.25):.0f}%/{100*quantile(rel,.5):.0f}%/{100*quantile(rel,.75):.0f}%/{100*quantile(rel,.9):.0f}%")
        print(f"      a bid of view x(1+m) at -0.12 s above the final rival high: " + " ".join(f"m={int(100*mg)}%:{cover(mg)}/{len(sel)}" for mg in (0.0001, .05, .10, .15, .25, .50, 1.0)) +
              f" | rounds with a rival bid inside the last 0.12 s: {sum(1 for x in sel if x['l12'])}, of which it raised the high: {sum(1 for x in sel if x['l12up'] > x['pre12'])}")
    return rows

rows = run("all teams", None)
run("without Byte", "Byte")
# exact lateness of the borderline bids
for m in ms:
    for r in m.rounds:
        for t, tm, a, _ in r["bids"]:
            if 0.10 <= r["end"] - t <= 0.14:
                print(f"   borderline {m.key} r{r['n']} {short(tm)} {a} lateness {r['end']-t:.4f}")
# by match: top-store detail of view vs final
for m in ms:
    out = []
    for r in m.rounds:
        if m.cls[r["store"]] != "top":
            continue
        vis = max((a for t, _, a, _ in r["bids"] if t <= r["end"] - LOOK), default=0)
        out.append(f"r{r['n']}:{vis//1000}k->{r['price']//1000}k")
    print(f"  {m.key} top stores view->final: " + " ".join(out))
