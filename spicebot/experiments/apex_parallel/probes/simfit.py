"""Simulated league (enhanced_v3 in the focus seat): what a customer and a credit of starting cash are worth,
and what kelly_bidder buys. Usage: python3 simfit.py base/<cell>.json ..."""
import json, sys, statistics, math, os
from collections import defaultdict

def fit(X, y):
    k = len(X[0]); n = len(X)
    A = [[sum(x[i] * x[j] for x in X) for j in range(k)] for i in range(k)]
    b = [sum(x[i] * yy for x, yy in zip(X, y)) for i in range(k)]
    M = [row[:] + [1.0 if i == j else 0.0 for j in range(k)] for i, row in enumerate(A)]
    for i in range(k):
        p = M[i][i]
        for j in range(2 * k): M[i][j] /= p
        for r in range(k):
            if r != i:
                f = M[r][i]
                for j in range(2 * k): M[r][j] -= f * M[i][j]
    inv = [row[k:] for row in M]
    coef = [sum(inv[i][j] * b[j] for j in range(k)) for i in range(k)]
    res = [yy - sum(c * xi for c, xi in zip(coef, x)) for x, yy in zip(X, y)]
    s2 = sum(r * r for r in res) / max(1, n - k)
    se = [math.sqrt(s2 * inv[i][i]) for i in range(k)]
    return coef, se, res

for path in sys.argv[1:]:
    recs = json.load(open(path))
    rows = [r for rec in recs for r in rec['rows'] if not r['dnq'] and r['customers'] > 0]
    X = [(r['customers'], 100000 - r['paid'], 1.0) for r in rows]
    y = [r['score'] for r in rows]
    coef, se, res = fit(X, y)
    poor = [e for r, e in zip(rows, res) if 100000 - r['paid'] < 12000]
    rich = [e for r, e in zip(rows, res) if 100000 - r['paid'] > 60000]
    line = (f"{os.path.basename(path)[:-5]:28s} n={len(rows):4d} customer {coef[0]:5.0f}+-{1.96*se[0]:3.0f}  cash0 {coef[1]:5.2f}+-{1.96*se[1]:4.2f}  "
            f"residual: cash0<12k {statistics.fmean(poor) if poor else 0:8.0f} (n={len(poor)}), cash0>60k {statistics.fmean(rich) if rich else 0:8.0f} (n={len(rich)})")
    print(line)
    by = defaultdict(list)
    for rec in recs:
        for r in rec['rows']:
            by[r['entry']].append(r)
    for name in ('kelly_bidder', 'Focus'):
        rr = [r for e, v in by.items() if e.startswith(name) for r in v]
        if rr:
            m = statistics.fmean
            print(f"      {name:14s} rank {m(r['rank'] for r in rr):5.2f} score {m(r['score'] for r in rr):9.0f} customers {m(r['customers'] for r in rr):4.0f} "
                  f"paid {m(r['paid'] for r in rr):6.0f} stores {m(r['stores'] for r in rr):.2f} credits per customer bought {m(r['paid'] for r in rr) / max(1, m(r['customers'] for r in rr)):5.0f}")
    allr = [r for rec in recs for r in rec['rows'] if r['customers'] > 0]
    print(f"      field: paid per customer {sum(r['paid'] for r in allr) / sum(r['customers'] for r in allr):5.0f}; stores sold per game {sum(r['stores'] for rec in recs for r in rec['rows']) / len(recs):.1f}; teams {len(recs[0]['rows'])}")
