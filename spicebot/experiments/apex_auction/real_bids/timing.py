"""Items 4 and 5: bid timing, and what a bidder who looks at -0.45 s and lands at -0.12 s would have missed."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *
import statistics as st

ms = load_all()
LOOK, ARRIVE = 0.45, 0.12

def dist(label, xs):
    qs = " ".join(f"{quantile(xs, q):5.2f}" for q in (.05, .25, .5, .75, .95))
    sh = " ".join(f"{100*sum(1 for v in xs if v <= c)/len(xs):5.1f}%" for c in (0.12, 0.25, 0.5, 1.0, 2.0))
    print(f"  {label:26s} n={len(xs):4d}  q5/25/50/75/95: {qs}   share within last 0.12/0.25/0.5/1/2 s: {sh}   min {min(xs):.3f}")

allb, winb, dec = [], [], []
for m in ms:
    b = [r["end"] - t for r in m.rounds for t, _, _, _ in r["bids"]]
    w = [r["end"] - r["bids"][-1][0] for r in m.rounds if r["bids"]]
    print(f"== {m.key}")
    dist("all bids", b)
    dist("winning bids", w)
    allb += b; winb += w
print("== all four")
dist("all bids", allb)
dist("winning bids", winb)
# winning bids by class
for cls in ("top", "rest"):
    w = [r["end"] - r["bids"][-1][0] for m in ms for r in m.rounds if r["bids"] and m.cls[r["store"]] == cls]
    dist(f"winning bids, {cls} stores", w)
big = [r["end"] - r["bids"][-1][0] for m in ms for r in m.rounds if r["bids"] and r["price"] >= 25000]
dist("winning bids >= 25000", big)
lat = sorted((r["end"] - t, m.key, r["n"], tm, a) for m in ms for r in m.rounds for t, tm, a, _ in r["bids"])[:8]
print("  latest accepted bids: " + "; ".join(f"{l:.3f}s {k} r{n} {short(tm)} {a}" for l, k, n, tm, a in lat))
print("  bids stamped after the round end:", sum(1 for m in ms for r in m.rounds for t, _, _, _ in r["bids"] if t > r["end"]))
# earliest bids: delay after round start
first = [r["bids"][0][0] - r["start"] for m in ms for r in m.rounds if r["bids"]]
print(f"  first bid of a round, seconds after round start: min {min(first):.3f} q25 {quantile(first,.25):.2f} med {quantile(first,.5):.2f} q75 {quantile(first,.75):.2f}")
allfirst = sorted(t - r["start"] for m in ms for r in m.rounds for t, _, _, _ in r["bids"])
print(f"  earliest bids after start: {[round(v,3) for v in allfirst[:6]]}")

print("== item 5: look at -0.45 s, land at -0.12 s (all recorded teams count as rivals)")
def item5(rounds_sel, label):
    rows = []
    for m, r in rounds_sel:
        if not r["bids"]:
            continue
        vis = max((a for t, _, a, _ in r["bids"] if t <= r["end"] - LOOK), default=0)
        fin = r["price"]
        after = [(t, tm, a) for t, tm, a, _ in r["bids"] if t > r["end"] - LOOK]
        last012 = [(t, tm, a) for t, tm, a, _ in r["bids"] if t > r["end"] - ARRIVE]
        mid = [(t, tm, a) for t, tm, a, _ in r["bids"] if r["end"] - LOOK < t <= r["end"] - ARRIVE]
        rows.append((m.key, r["n"], vis, fin, len(after), len(last012), len(mid), m.cls[r["store"]]))
    n = len(rows)
    moved = [x for x in rows if x[3] > x[2]]
    gaps = [x[3] - x[2] for x in moved]
    rel = [(x[3] - x[2]) / x[2] for x in moved if x[2] > 0]
    zero = sum(1 for x in moved if x[2] == 0)
    l012 = [x for x in rows if x[5] > 0]
    print(f"  {label}: rounds with bids {n}; final above the -0.45 s view in {len(moved)} ({100*len(moved)/n:.0f}%); of those the view was 0 in {zero}")
    if gaps:
        print(f"     absolute gap q10/25/50/75/90/max: " + " ".join(f"{quantile(gaps,q):.0f}" for q in (.1, .25, .5, .75, .9, 1)))
    if rel:
        print(f"     relative gap (view>0, n={len(rel)}) q10/25/50/75/90/max: " + " ".join(f"{100*quantile(rel,q):.1f}%" for q in (.1, .25, .5, .75, .9, 1)))
    print(f"     rounds with a bid in the last 0.12 s: {len(l012)} ({100*len(l012)/n:.0f}%); rounds with a bid between -0.45 and -0.12: {sum(1 for x in rows if x[6]>0)}")
    return rows
allr = [(m, r) for m in ms for r in m.rounds]
rows = item5(allr, "all 4 matches")
for m in ms:
    item5([(m, r) for r in m.rounds], m.key)
item5([(m, r) for m in ms for r in m.rounds if m.cls[r["store"]] == "top"], "top stores")
item5([(m, r) for m in ms for r in m.rounds if m.cls[r["store"]] == "rest"], "rest stores")
# who bids in the last 0.12 s and by how much they lift the high
late = [(m.key, r["n"], tm, a, max((x[2] for x in r["bids"] if x[0] < t), default=0), r["end"] - t, m.cls[r["store"]])
        for m in ms for r in m.rounds for t, tm, a, _ in r["bids"] if t > r["end"] - ARRIVE]
print("  bids in the last 0.12 s: " + "; ".join(f"{k} r{n} {short(tm)} {a} (over {p}, {l:.2f}s, {c})" for k, n, tm, a, p, l, c in late))
