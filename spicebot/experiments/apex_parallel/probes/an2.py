import json, sys, statistics
from collections import defaultdict, Counter
recs = json.load(open(sys.argv[1]))
mean = lambda v: statistics.fmean(v) if v else float('nan')
kdist = Counter(); bynz = defaultdict(lambda: defaultdict(list))
zone_k_by_pos = defaultdict(list)
for rec in recs:
    owner = {r['store']: r['winner'] for r in rec['rounds']}
    zones_of = defaultdict(list)
    for z in rec['zones']:
        k = sum(1 for s in z['stores'] if owner.get(s))
        kdist[(len(z['stores']), k)] += 1
        for s in z['stores']:
            zones_of[s].append(z['id'])
    nl = len(rec['lots'])
    zid_sorted = sorted(z['id'] for z in rec['zones'])
    for z in rec['zones']:
        k = sum(1 for s in z['stores'] if owner.get(s))
        pos = zid_sorted.index(z['id']) * 6 // len(zid_sorted)
        zone_k_by_pos[pos].append((len(z['stores']), k, z['pop']))
    for r in rec['rounds']:
        nz = len(zones_of[r['store']])
        b = min(5, r['lot'] * 6 // nl)
        d = bynz[(nz, b)]
        d['n'].append(1); d['sold'].append(1 if r['winner'] else 0)
        if r['winner']:
            d['price'].append(r['price']); d['cust'].append(r['customers'])
print('zone position -> stores in zone, owners at end, pop, pop/owners')
for pos in sorted(zone_k_by_pos):
    v = zone_k_by_pos[pos]
    print(pos+1, f"{mean([a for a,_,_ in v]):.2f} {mean([b for _,b,_ in v]):.2f} {mean([c for _,_,c in v]):.0f} {mean([c/max(1,b) for _,b,c in v]):.0f}  zero-owner zones {sum(1 for _,b,_ in v if b==0)}/{len(v)}")
print('stores by (zones served, part): n, sold share, price, customers, price/cust')
for key in sorted(bynz):
    d = bynz[key]
    print(key, len(d['n']), f"{mean(d['sold']):.2f} {mean(d['price']):.0f} {mean(d['cust']):.0f} {sum(d['price'])/max(1,sum(d['cust'])):.0f}")
