# ruff: noqa  (one-off analysis script of the pricing agent; see docs/apex/pricing.md, STATUS AT PAUSE)
import sys
from arena.apex_pricing_real import load, customers
m = load(sys.argv[1])
want = sys.argv[2:]
print("reservation", round(m.reservation, 2), "one-tick best price at cost 20:", round((m.reservation + 20.2) / 2, 1))
# connected components of zones
comp = {}
for z in m.zones:
    comp[z] = z
def find(z):
    while comp[z] != z: z = comp[z]
    return z
for s, zs in m.zones_of.items():
    for z in zs[1:]:
        comp[find(z)] = find(zs[0])
groups = {}
for z in m.zones: groups.setdefault(find(z), []).append(z)
print("components:", [(len(v), sum(len(m.zones[z][1]) for z in v)) for v in groups.values()])
for z, (pop, ids) in sorted(m.zones.items()):
    names = [f"{s}:{m.owner.get(s, '-')}{'*' if len(m.zones_of[s]) > 1 else ''}" for s in ids]
    if not want or any(w in n for w in want for n in names):
        print(f"zone {z} pop {pop}: " + ", ".join(names))
        for s in ids:
            if s not in m.owner: continue
            rs = m.rows[s]
            def ph(a, b):
                sold = sum(rs[t].sold for t in range(a, b + 1) if t in rs); rev = sum(rs[t].revenue for t in range(a, b + 1) if t in rs)
                dem = sum(rs[t].demanded for t in range(a, b + 1) if t in rs)
                r = rs[b].rating if rs.get(b) and rs[b].rating is not None else float('nan')
                return f"{rev / sold if sold else 0:5.1f}/{sold / (b - a + 1):4.0f}u/{(sold / dem if dem else 0):4.2f}/r{r:4.2f}"
            c0 = customers(m, s, 1)
            gross = sum(r.revenue - r.sold * m.unit_cost for r in rs.values())
            print(f"     {s:4d} {m.owner[s][:14]:14s} zones {m.zones_of[s]} start cust {c0:5.0f}  " + "  ".join(ph(a, b) for a, b in ((2, 50), (51, 150), (151, 300), (301, 500))) + f"   gross/start cust {gross / c0:6.0f}")
