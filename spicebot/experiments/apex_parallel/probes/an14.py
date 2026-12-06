"""What the focus seat bought under two settings, game by game: lot, price, final customers of the store, zones."""
import json, sys, statistics
from collections import defaultdict
a = json.load(open(sys.argv[1])); b = json.load(open(sys.argv[2]))
def buys(rec):
    focus = [t for t, v in rec['teams'].items() if v['entry'] == 'Focus'][0]
    nz = defaultdict(int)
    for z in rec['zones']:
        for s in z['stores']: nz[s] += 1
    out = []
    for r in rec['rounds']:
        if r['winner'] == focus:
            out.append((r['lot'], r['price'], r['customers'], nz[r['store']], r['solo']))
    lots = max(r['lot'] for r in rec['rounds']) + 1
    return out, lots, rec['teams'][focus]
m = statistics.fmean
for name, d in (('A ' + json.dumps(a['setting']), a), ('B ' + json.dumps(b['setting']), b)):
    allb = []; firsts = []; seconds = []
    for rec in d['recs']:
        out, lots, row = buys(rec)
        out.sort()
        allb += [(o, lots) for o in out]
        if out: firsts.append((out[0], lots))
        if len(out) > 1: seconds.append((out[1], lots))
    print(name)
    for label, sel in (('first store', firsts), ('second store', seconds)):
        if not sel: continue
        print(f"   {label:12s} n={len(sel):3d} lot {m(o[0] for o, _ in sel):4.1f} of {m(l for _, l in sel):4.1f}  price {m(o[1] for o, _ in sel):6.0f}  "
              f"customers {m(o[2] for o, _ in sel):4.0f}  two-zone {m(1 if o[3] >= 2 else 0 for o, _ in sel):.2f}  alone-in-zone customers {m(o[4] for o, _ in sel):4.0f}  "
              f"price per customer {sum(o[1] for o, _ in sel) / sum(o[2] for o, _ in sel):4.0f}")
    # by phase
    for lo, hi in ((0, .34), (.34, .67), (.67, 1.01)):
        sel = [o for o, l in allb if lo <= o[0] / l < hi]
        if sel: print(f"   bought in phase {lo:.2f}-{hi:.2f}: {len(sel) / len(d['recs']):.2f} per game, price {m(o[1] for o in sel):6.0f}, customers {m(o[2] for o in sel):4.0f}, two-zone {m(1 if o[3] >= 2 else 0 for o in sel):.2f}")
diff = []
for ra, rb in zip(a['recs'], b['recs']):
    fa = [t for t, v in ra['teams'].items() if v['entry'] == 'Focus'][0]
    diff.append(rb['teams'][fa]['customers'] - ra['teams'][fa]['customers'])
print(f"B - A customers per game: mean {m(diff):.0f}, B better {sum(1 for x in diff if x > 0)}, A better {sum(1 for x in diff if x < 0)}, quartiles {statistics.quantiles(diff, n=4)}")
