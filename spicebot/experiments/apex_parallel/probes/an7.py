import json, sys, statistics
from collections import defaultdict
recs = json.load(open(sys.argv[1]))
mean = lambda v: statistics.fmean(v) if v else float('nan')
# relative naive appeal at the time the lot opens: A_t = sum_z P_z/(1+known rival owners in z); x = A/Amax over not-yet-closed stores
bins = defaultdict(lambda: defaultdict(list))
for rec in recs:
    zones_of = defaultdict(list); pop = {}; zstores = {}
    for z in rec['zones']:
        pop[z['id']] = z['pop']; zstores[z['id']] = z['stores']
        for s in z['stores']: zones_of[s].append(z['id'])
    owner = {}
    by_lot = defaultdict(list)
    for r in rec['rounds']: by_lot[r['lot']].append(r)
    closed = set()
    nl = len(rec['lots'])
    for lot in sorted(by_lot):
        def A(s):
            return sum(pop[z] / (1 + sum(1 for t in zstores[z] if owner.get(t))) for z in zones_of[s])
        live = [s for s in zones_of if s not in closed]
        amax = max(A(s) for s in live)
        phase = min(2, lot * 3 // nl)
        for r in by_lot[lot]:
            x = A(r['store']) / amax
            b = min(9, int(x * 10))
            d = bins[(phase, b)]
            d['sold'].append(1 if r['winner'] else 0)
            d['high'].append(r['high'])
        for r in by_lot[lot]:
            closed.add(r['store'])
            if r['winner']: owner[r['store']] = r['winner']
print('phase, x-bin: n, sold share, mean high bid, median high bid')
for key in sorted(bins):
    d = bins[key]
    print(key, len(d['sold']), f"{mean(d['sold']):.2f} {mean(d['high']):.0f} {statistics.median(d['high']):.0f}")
