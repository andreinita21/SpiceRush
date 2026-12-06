import json, sys, statistics
from collections import defaultdict
recs = json.load(open(sys.argv[1]))
edges = [0, 1, 1000, 3000, 8000, 15000, 30000, 50000, 10**9]
lab = ['unbid', '<=1k', '1-3k', '3-8k', '8-15k', '15-30k', '30-50k', '>50k']
tab = defaultdict(lambda: [0]*8)
for rec in recs:
    zones_of = defaultdict(list)
    for z in rec['zones']:
        for s in z['stores']: zones_of[s].append(z['id'])
    nl = len(rec['lots'])
    for r in rec['rounds']:
        nz = len(zones_of[r['store']])
        part = min(2, r['lot']*3//nl)
        h = r['high']
        i = 0 if h == 0 else next(j for j in range(1, 8) if h <= edges[j+1])
        tab[(nz, part)][i] += 1
print('high bid of the round (share of rounds) by (zones, third of auction):', ' '.join(f'{x:>7s}' for x in lab))
for key in sorted(tab):
    t = tab[key]; n = sum(t)
    print(key, f'{n:5d}', ' '.join(f'{100*x/n:6.0f}%' for x in t))
