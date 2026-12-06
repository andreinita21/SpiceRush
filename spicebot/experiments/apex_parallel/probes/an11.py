"""Which feature predicts a serious rival bid, and is the price per expected customer flat?"""
import json, sys, statistics, math
from collections import defaultdict
recs = json.load(open(sys.argv[1]))
SER = 1000
rows = []   # (phase, x_max, x_R, contested, M, A, ntype)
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
    owner = {}; closed = set(); nl = len(rec['lots'])
    teams = len(rec['teams']); owned = defaultdict(int)
    for lot in sorted(by_lot):
        def A(s):
            return sum(pop[z] / (1 + sum(1 for t in zstores[z] if owner.get(t))) for z in zones_of[s])
        live = [s for s in zones_of if s not in closed]
        vals = sorted((A(s) for s in live), reverse=True)
        R = sum(2 - owned[t] for t in rec['teams'] if t != focus)
        aR = vals[min(len(vals) - 1, max(0, R - 1))]
        phase = min(2, lot * 3 // nl)
        for r in by_lot[lot]:
            a = A(r['store'])
            M = rival_max[r['store']]
            rows.append((phase, a / vals[0], a / aR, 1 if M > SER else 0, M, a, len(zones_of[r['store']]), len(live), R))
        for r in by_lot[lot]:
            closed.add(r['store'])
            if r['winner']:
                owner[r['store']] = r['winner']; owned[r['winner']] += 1
def table(idx, edges, label):
    print(label)
    for ph in (0, 1, 2):
        line = f"  phase {ph}:"
        for lo, hi in zip(edges, edges[1:]):
            sel = [r for r in rows if r[0] == ph and lo <= r[idx] < hi]
            if len(sel) < 8: line += f" [{lo:.2f}: n={len(sel)}]"; continue
            c = statistics.fmean(r[3] for r in sel)
            rho = [r[4] / r[5] for r in sel if r[3]]
            line += f" [{lo:.2f}: n={len(sel)} p={c:.2f} rho={statistics.median(rho) if rho else float('nan'):.0f}]"
        print(line)
table(1, [0, .3, .45, .6, .75, .9, 1.01], 'x = A / best remaining')
table(2, [0, .6, .8, 1.0, 1.2, 1.5, 2.0, 9], 'x = A / R-th best remaining (R = rival open slots)')
# supply vs slots by phase
for ph in (0, 1, 2):
    sel = [r for r in rows if r[0] == ph]
    print(f"phase {ph}: remaining stores {statistics.fmean(r[7] for r in sel):.1f} rival slots {statistics.fmean(r[8] for r in sel):.1f}")
