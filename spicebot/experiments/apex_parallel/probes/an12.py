"""Does being the best store of its lot matter beyond relative appeal? rival max / unit by (x-bin, lot-relative bin)."""
import json, sys, statistics
from collections import defaultdict
recs = json.load(open(sys.argv[1]))
rows = []
for rec in recs:
    focus = [t for t, v in rec['teams'].items() if v['entry'] == 'Focus'][0]
    zones_of = defaultdict(list); pop = {}; zstores = {}
    for z in rec['zones']:
        pop[z['id']] = z['pop']; zstores[z['id']] = z['stores']
        for s in z['stores']: zones_of[s].append(z['id'])
    rival_max = defaultdict(int)
    for b in rec['log']:
        if b['team'] != focus and b['amount'] <= b['balance']:
            rival_max[b['store']] = max(rival_max[b['store']], b['amount'])
    by_lot = defaultdict(list)
    for r in rec['rounds']: by_lot[r['lot']].append(r)
    owner = {}; closed = set(); owned = defaultdict(int); paid = defaultdict(int)
    for lot in sorted(by_lot):
        def A(s):
            return sum(pop[z] / (1 + sum(1 for t in zstores[z] if owner.get(t))) for z in zones_of[s])
        live = [s for s in zones_of if s not in closed]
        vals = {s: A(s) for s in live}
        best = max(vals.values())
        rivals = [t for t in rec['teams'] if t != focus]
        cash = sum(100000 - paid[t] for t in rivals if owned[t] < 2)
        R = sum(2 - owned[t] for t in rivals)
        top = sorted(vals.values(), reverse=True)[:max(1, R)]
        level = cash / sum(top)
        lot_best = max(vals[r['store']] for r in by_lot[lot])
        n_lot = len(by_lot[lot])
        for r in by_lot[lot]:
            s = r['store']
            rows.append((vals[s] / best, vals[s] / lot_best, rival_max[s] / (level * vals[s]), n_lot))
        for r in by_lot[lot]:
            closed.add(r['store'])
            if r['winner']:
                owner[r['store']] = r['winner']; owned[r['winner']] += 1; paid[r['winner']] += r['price']
m = statistics.fmean
print("x-bin | lot-relative < 0.7 | 0.7-0.99 | top of lot (>= 0.99):  n, P(rival bid), median ratio when bid, P(ratio < 0.3), P(ratio<0.6)")
for lo, hi in ((0, .35), (.35, .5), (.5, .7), (.7, 1.01)):
    line = f"  x {lo:.2f}-{hi:.2f}:"
    for ylo, yhi in ((0, .7), (.7, .99), (.99, 1.01)):
        sel = [r for r in rows if lo <= r[0] < hi and ylo <= r[1] < yhi]
        if len(sel) < 10: line += f" [n={len(sel)}]"; continue
        bid = [r[2] for r in sel if r[2] > 0.02]
        line += f" [n={len(sel)} p={len(bid)/len(sel):.2f} med={statistics.median(bid) if bid else 0:.2f} <.3:{m(1 if r[2] < .3 else 0 for r in sel):.2f} <.6:{m(1 if r[2] < .6 else 0 for r in sel):.2f}]"
    print(line)
