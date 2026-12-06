"""Item 6: the two Sunday40 matches (game 7 and game 12) store by store; plus price-vs-quality rank correlation per match."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *
import statistics as st

ms = {m.key: m for m in load_all()}

def ranks(xs):
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    rk = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        for k in range(i, j + 1):
            rk[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return rk

def pearson(a, b):
    ma, mb = st.fmean(a), st.fmean(b)
    num = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    den = (sum((x - ma) ** 2 for x in a) * sum((y - mb) ** 2 for y in b)) ** 0.5
    return num / den if den else float("nan")

def spearman(a, b):
    return pearson(ranks(a), ranks(b))

for k, m in ms.items():
    q = [m.quality(r["store"]) for r in m.rounds]
    p = [r["price"] for r in m.rounds]
    sold = [(m.quality(r["store"]), r["price"]) for r in m.rounds if r["winner"]]
    rest = [(m.quality(r["store"]), r["price"]) for r in m.rounds if m.cls[r["store"]] == "rest"]
    top = [(m.quality(r["store"]), r["price"]) for r in m.rounds if m.cls[r["store"]] == "top"]
    print(f"{k}: Spearman(price, quality) all 40 (unsold=0): {spearman(q, p):.2f}; sold only: {spearman(*zip(*sold)):.2f}; within rest: {spearman(*zip(*rest)):.2f}; within top: {spearman(*zip(*top)):.2f}; "
          f"Spearman(price, round no): {spearman([r['n'] for r in m.rounds], p):.2f}; credits per quality-customer: top {sum(x[1] for x in top)/sum(x[0] for x in top):.0f}, rest {sum(x[1] for x in rest)/sum(x[0] for x in rest):.0f}")

a, b = ms["g7"], ms["g12"]
same_geo = all(a.zones[z][1] == b.zones[z][1] and a.zones[z][2] == b.zones[z][2] for z in a.zones) and set(a.stores) == set(b.stores)
print("same zones, populations and store-zone links in g7 and g12:", same_geo, "| same round order:", [r["store"] for r in a.rounds] == [r["store"] for r in b.rounds])
pa = {r["store"]: r for r in a.rounds}
pb = {r["store"]: r for r in b.rounds}
sids = sorted(a.stores, key=lambda s: -a.quality(s))
x = [pa[s]["price"] for s in sids]
y = [pb[s]["price"] for s in sids]
both = [s for s in sids if pa[s]["winner"] and pb[s]["winner"]]
print(f"winning bid by store, g7 vs g12: Spearman all 40 (unsold=0) {spearman(x, y):.2f}, Pearson {pearson(x, y):.2f}; sold in both ({len(both)}): Spearman {spearman([pa[s]['price'] for s in both], [pb[s]['price'] for s in both]):.2f}")
for cls in ("top", "rest"):
    sel = [s for s in sids if a.cls[s] == cls]
    xs = [pa[s]["price"] for s in sel]; ys = [pb[s]["price"] for s in sel]
    print(f"  {cls}: n {len(sel)}  g7 mean {st.fmean(xs):.0f} median {st.median(xs):.0f} | g12 mean {st.fmean(ys):.0f} median {st.median(ys):.0f} | Spearman within class {spearman(xs, ys):.2f} | "
          f"abs diff median {st.median([abs(u-v) for u, v in zip(xs, ys)]):.0f}; within x2 of each other: {sum(1 for u, v in zip(xs, ys) if min(u, v) > 0 and max(u, v) <= 2*min(u, v))}/{len(sel)}")
for lab, lo, hi in (("rank 11-20", 11, 20), ("rank 21-30", 21, 30), ("rank 31-40", 31, 40)):
    sel = [s for s in sids if lo <= a.qrank[s] <= hi]
    xs = [pa[s]["price"] for s in sel]; ys = [pb[s]["price"] for s in sel]
    print(f"  {lab}: g7 mean {st.fmean(xs):.0f} median {st.median(xs):.0f} | g12 mean {st.fmean(ys):.0f} median {st.median(ys):.0f}")
print("  store  q    z | g7: rd winner       price | g12: rd winner       price")
for s in sids:
    ra, rb = pa[s], pb[s]
    print(f"  {s:4d} {a.quality(s):5.1f}{'T' if a.cls[s]=='top' else ' '} {len(a.zones_of[s])} |     {ra['n']:2d} {short(ra['winner'] or '-'):11s} {ra['price']:6d} |      {rb['n']:2d} {short(rb['winner'] or '-'):11s} {rb['price']:6d}")
print("teams present in both (same name):")
for t in a.names:
    if t in b.names:
        wa = [(a.quality(r["store"]), a.cls[r["store"]], r["price"], r["n"], r["store"]) for r in a.rounds if r["winner"] == t]
        wb = [(b.quality(r["store"]), b.cls[r["store"]], r["price"], r["n"], r["store"]) for r in b.rounds if r["winner"] == t]
        f = lambda w: " + ".join(f"#{s} q{q:.0f}{'T' if c=='top' else ''} {p} (r{n})" for q, c, p, n, s in w)
        print(f"  {short(t):9s} g7 [{f(wa)}] rank {a.rank[t]} | g12 [{f(wb)}] rank {b.rank[t]}")
