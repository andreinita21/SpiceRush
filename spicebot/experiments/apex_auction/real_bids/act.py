"""Item 7 support: how often a given bid would have been above every recorded bid; what the scoreboard followed."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *
from sunday import spearman
import statistics as st

ms = load_all()
print("== a bid of X above every recorded bid of the round (no-bid rounds count as won), by class and third")
XS_TOP = (25000, 50000, 60000, 70000, 80000, 85000, 90000, 93500, 95500)
XS_REST = (51, 1000, 2500, 5000, 10000, 15000, 25000, 45000, 60000, 80000)
def wins(sel, xs):
    return "  ".join(f"{x//1000 if x>=1000 else x}{'k' if x>=1000 else ''}:{sum(1 for r in sel if x > r['price'])}/{len(sel)}" for x in xs)
for cls, xs in (("top", XS_TOP), ("rest", XS_REST)):
    allsel = [r for m in ms for r in m.rounds if m.cls[r["store"]] == cls]
    print(f" {cls} all 4 matches: {wins(allsel, xs)}")
    for m in ms:
        print(f"    {m.key}: {wins([r for r in m.rounds if m.cls[r['store']] == cls], xs)}")
    for lab, lo, hi in (("r1-13", 1, 13), ("r14-27", 14, 27), ("r28-40", 28, 40)):
        print(f"    {lab}: {wins([r for r in allsel if lo <= r['n'] <= hi], xs)}")
# top stores by number of rivals still holding >= 85k and a slot
alltop = [(m, r) for m in ms for r in m.rounds if m.cls[r["store"]] == "top"]
def e85(m, r):
    return sum(1 for t in m.names if r["slots"][t] > 0 and r["cash"][t] >= 85000)
for lab, lo, hi in (("e85>=15", 15, 99), ("e85 10-14", 10, 14), ("e85 5-9", 5, 9), ("e85 0-4", 0, 4)):
    sel = [r for m, r in alltop if lo <= e85(m, r) <= hi]
    print(f"  top stores with {lab}: n {len(sel)} prices {sorted(r['price'] for r in sel)} median {st.median([r['price'] for r in sel]):.0f}")
# second quarter by quality ("decent" stores): rank 11-20
for lab, lo, hi in (("rank 11-20", 11, 20), ("rank 21-30", 21, 30), ("rank 31-40", 31, 40)):
    for m in ms:
        sel = [r for r in m.rounds if lo <= m.qrank[r["store"]] <= hi]
        print(f"  {lab} {m.key}: q {min(m.quality(r['store']) for r in sel):.0f}-{max(m.quality(r['store']) for r in sel):.0f} prices {sorted(r['price'] for r in sel)}")
# two-zone vs one-zone
for z in (1, 2):
    sel = [r for m in ms for r in m.rounds if len(m.zones_of[r["store"]]) == z]
    p = [r["price"] for r in sel]
    print(f"  {z}-zone stores: n {len(sel)} no-bid {sum(1 for r in sel if not r['winner'])} median {st.median(p):.0f} mean {st.fmean(p):.0f} q25 {quantile(p,.25):.0f} q75 {quantile(p,.75):.0f} under 5000: {sum(1 for v in p if v < 5000)}")
print("== scoreboard vs auction (per match): Spearman of final score with customers bought / credits paid / stores")
for m in ms:
    cust = {t: 0.0 for t in m.names}; paid = {t: 0 for t in m.names}; n = {t: 0 for t in m.names}; topn = {t: 0 for t in m.names}
    for r in m.rounds:
        if r["winner"]:
            cust[r["winner"]] += m.customers(r["store"]); paid[r["winner"]] += r["price"]; n[r["winner"]] += 1
            topn[r["winner"]] += m.cls[r["store"]] == "top"
    ts = m.names
    sc = [m.score[t] for t in ts]
    with_top = [m.rank[t] for t in ts if topn[t] > 0]
    without = [m.rank[t] for t in ts if topn[t] == 0]
    print(f"  {m.key}: score~customers {spearman(sc, [cust[t] for t in ts]):.2f}  score~paid {spearman(sc, [paid[t] for t in ts]):.2f}  score~cash kept {spearman(sc, [100000-paid[t] for t in ts]):.2f} | "
          f"mean rank with a top store {st.fmean(with_top):.1f} (n {len(with_top)}) vs without {st.fmean(without):.1f} (n {len(without)}) | top-5 teams' customers/paid: " +
          " ".join(f"{short(t)}:{cust[t]:.0f}/{paid[t]//1000}k" for t in sorted(ts, key=lambda t: m.rank[t])[:5]))
    print(f"        customers per 1000 credits paid: top stores {sum(m.customers(r['store']) for r in m.rounds if r['winner'] and m.cls[r['store']]=='top')/sum(r['price'] for r in m.rounds if m.cls[r['store']]=='top')*1000:.1f}, rest {sum(m.customers(r['store']) for r in m.rounds if r['winner'] and m.cls[r['store']]=='rest')/max(1,sum(r['price'] for r in m.rounds if m.cls[r['store']]=='rest'))*1000:.1f}")
