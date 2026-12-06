import json, sys, statistics
from collections import defaultdict
recs = json.load(open(sys.argv[1]))
mean = lambda v: statistics.fmean(v) if v else float('nan')
best1, best2, pos1, cheap, tot = [], [], [], [], []
for rec in recs:
    zones_of = defaultdict(list); pop = {}
    for z in rec['zones']:
        pop[z['id']] = z['pop']
        for s in z['stores']: zones_of[s].append(z['id'])
    owner = {r['store']: r['winner'] for r in rec['rounds']}
    k = {z['id']: sum(1 for s in z['stores'] if owner.get(s)) for z in rec['zones']}
    nl = len(rec['lots'])
    vals = []
    for r in rec['rounds']:
        if r['outcome'] == 'NO_BIDS':
            v = sum(pop[z] / (k[z] + 1) for z in zones_of[r['store']])
            vals.append((v, r['lot'] / max(1, nl - 1), r['store'], tuple(zones_of[r['store']])))
    vals.sort(reverse=True)
    # best pair in different zones (no shared zone), second adjusted
    if vals:
        a = vals[0]
        best1.append(a[0]); pos1.append(a[1])
        # second: recompute with first taken
        k2 = dict(k)
        for z in a[3]: k2[z] += 1
        v2 = max((sum(pop[z] / (k2[z] + 1) for z in b[3]) for b in vals[1:]), default=0)
        best2.append(v2); tot.append(a[0] + v2)
print(f"best unbid store: {mean(best1):.0f} customers (at position {mean(pos1):.2f}); second {mean(best2):.0f}; pair {mean(tot):.0f}  p10 {sorted(tot)[len(tot)//10]:.0f}")
