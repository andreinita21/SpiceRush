import json, sys, statistics
from collections import defaultdict
recs = json.load(open(sys.argv[1]))
# For each round: the highest early (non-final) bid = visible lead at the final slice; was it topped at the final slice?
buckets = [(1, 10), (10, 1000), (1000, 10000), (10000, 30000), (30000, 60000), (60000, 10**9)]
res = defaultdict(lambda: [0, 0, []])   # (ntype, bucket) -> [n, topped, ratio list]
unled = defaultdict(lambda: [0, 0, []])
for rec in recs:
    zones_of = defaultdict(list)
    for z in rec['zones']:
        for s in z['stores']: zones_of[s].append(z['id'])
    early = defaultdict(int)
    for b in rec['log']:
        if not b['final']:
            early[b['store']] = max(early[b['store']], b['amount'])
    for r in rec['rounds']:
        nt = len(zones_of[r['store']])
        h = early.get(r['store'], 0)
        if h == 0:
            u = unled[nt]; u[0] += 1
            if r['high'] > 0: u[1] += 1; u[2].append(r['high'])
            continue
        for lo, hi in buckets:
            if lo <= h < hi:
                d = res[(nt, lo)]; d[0] += 1
                if r['high'] > h: d[1] += 1; d[2].append(r['high'] / h)
med = lambda v: statistics.median(v) if v else float('nan')
for nt in (1, 2):
    u = unled[nt]
    print(f"zones={nt} no early lead: n={u[0]} bid at final {u[1]/max(1,u[0]):.2f} median closing {med(u[2]):.0f}")
    for lo, hi in buckets:
        d = res[(nt, lo)]
        if d[0]:
            print(f"   early lead >= {lo:6d}: n={d[0]:4d} topped {d[1]/d[0]:.2f} median ratio {med(d[2]):.2f}")
