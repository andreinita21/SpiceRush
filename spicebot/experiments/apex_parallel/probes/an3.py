import json, sys, statistics
from collections import defaultdict, Counter
recs = json.load(open(sys.argv[1]))
mean = lambda v: statistics.fmean(v) if v else float('nan')
per = defaultdict(lambda: defaultdict(list))
for rec in recs:
    zones_of = defaultdict(list)
    for z in rec['zones']:
        for s in z['stores']: zones_of[s].append(z['id'])
    entry = {t: row['entry'] for t, row in rec['teams'].items()}
    nl = len(rec['lots'])
    got = defaultdict(lambda: [0, 0])
    for r in rec['rounds']:
        if not r['winner']: continue
        nz = len(zones_of[r['store']])
        p = per[entry[r['winner']]]
        p[f'price{nz}'].append(r['price']); p[f'cust{nz}'].append(r['customers']); p[f'when{nz}'].append(r['lot']/max(1,nl-1))
        got[r['winner']][nz-1] += 1
    for t, row in rec['teams'].items():
        p = per[row['entry']]
        p['n1'].append(got[t][0]); p['n2'].append(got[t][1]); p['customers'].append(row['customers']); p['paid'].append(row['paid'])
print(f"{'entry':28s} {'cust':>5s} {'paid':>6s} | {'#2z':>4s} {'price':>6s} {'cust':>5s} {'when':>5s} | {'#1z':>4s} {'price':>6s} {'cust':>5s} {'when':>5s}")
for e, p in sorted(per.items(), key=lambda kv: -mean(kv[1]['customers'])):
    print(f"{e:28s} {mean(p['customers']):5.0f} {mean(p['paid']):6.0f} | {mean(p['n2']):4.2f} {mean(p['price2']):6.0f} {mean(p['cust2']):5.0f} {mean(p['when2']):5.2f} | {mean(p['n1']):4.2f} {mean(p['price1']):6.0f} {mean(p['cust1']):5.0f} {mean(p['when1']):5.2f}")
