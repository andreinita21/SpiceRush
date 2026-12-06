import json, sys, statistics
from collections import defaultdict, Counter
recs = json.load(open(sys.argv[1]))
mean = lambda v: statistics.fmean(v) if v else float('nan')
def q(v, p):
    s = sorted(v); return s[min(len(s)-1, int(p*len(s)))] if s else float('nan')
# For each lot: state before (cash, slots per team), then prizes sold.
rows = defaultdict(list)
ratio_top = defaultdict(list)
for rec in recs:
    zones_of = defaultdict(list)
    for z in rec['zones']:
        for s in z['stores']: zones_of[s].append(z['id'])
    cash = {t: 100000 for t in rec['teams']}
    slots = {t: 2 for t in rec['teams']}
    by_lot = defaultdict(list)
    for r in rec['rounds']: by_lot[r['lot']].append(r)
    nl = len(rec['lots'])
    prizes_left = sum(1 for s in zones_of if len(zones_of[s]) == 2)
    for lot in sorted(by_lot):
        part = min(5, lot*6//nl)
        rich = sorted((cash[t] for t in cash if slots[t] > 0), reverse=True)
        n_slot = len(rich)
        lot_prizes = [r for r in by_lot[lot] if len(zones_of[r['store']]) == 2]
        for r in lot_prizes:
            if r['winner']:
                wc = cash[r['winner']]
                rank = sorted((cash[t] for t in cash if slots[t] > 0), reverse=True).index(wc) + 1
                rows[part].append((r['price'], wc, rich[0], rich[min(len(rich)-1, 2)], rank, n_slot, prizes_left, r['price']/wc, r['price']/rich[0]))
        rows[('state', part)].append((n_slot, sum(1 for c in rich if c >= 90000), sum(1 for c in rich if c >= 60000), prizes_left, sum(slots.values())))
        prizes_left -= len(lot_prizes)
        for r in by_lot[lot]:
            if r['winner']:
                cash[r['winner']] -= r['price']; slots[r['winner']] -= 1
print('part: prizes n | price mean p10 p50 p90 | winner cash | top rival cash | price/winner cash mean p50 p90 | price/top cash p50 p90 | winner cash rank')
for part in range(6):
    v = rows[part]
    if not v: continue
    pr = [x[0] for x in v]
    print(part+1, len(v), f"| {mean(pr):.0f} {q(pr,.1):.0f} {q(pr,.5):.0f} {q(pr,.9):.0f} | {mean([x[1] for x in v]):.0f} | {mean([x[2] for x in v]):.0f} | {mean([x[7] for x in v]):.2f} {q([x[7] for x in v],.5):.2f} {q([x[7] for x in v],.9):.2f} | {q([x[8] for x in v],.5):.2f} {q([x[8] for x in v],.9):.2f} | {mean([x[4] for x in v]):.1f}")
print('state before lots: teams with slot, with >=90k, with >=60k, prizes left, free slots')
for part in range(6):
    v = rows[('state', part)]
    print(part+1, ' '.join(f"{mean([x[i] for x in v]):.1f}" for i in range(5)))
