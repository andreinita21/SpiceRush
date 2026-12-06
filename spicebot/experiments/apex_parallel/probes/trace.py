import json, sys
from collections import defaultdict
recs = json.load(open(sys.argv[1]))
idx = [int(x) for x in sys.argv[2].split(',')]
who = sys.argv[3] if len(sys.argv) > 3 else 'Focus'
for rec in recs:
    if rec['index'] not in idx: continue
    zones_of = defaultdict(list)
    pop = {z['id']: z['pop'] for z in rec['zones']}
    for z in rec['zones']:
        for s in z['stores']: zones_of[s].append(z['id'])
    entry = {t: row['entry'] for t, row in rec['teams'].items()}
    me = [t for t, e in entry.items() if e == who][0]
    print(f"##### game {rec['index']}: {who} ends with {rec['teams'][me]}")
    by_lot = defaultdict(list)
    for r in rec['rounds']: by_lot[r['lot']].append(r)
    lot_of = {sid: i for i, lot in enumerate(rec['lots']) for sid in lot}
    bids = defaultdict(list)
    for b in rec['log']: bids[lot_of[b['store']]].append(b)
    for lot in sorted(by_lot):
        print(f" lot {lot}:")
        for r in by_lot[lot]:
            zs = zones_of[r['store']]
            nb = [b for b in bids[lot] if b['store'] == r['store']]
            fin = sorted((b['amount'] for b in nb if b['final']), reverse=True)
            early = sorted((b['amount'] for b in nb if not b['final']), reverse=True)
            mine = [(b['amount'], 'F' if b['final'] else 'e') for b in nb if b['team'] == me]
            print(f"   store {r['store']:3d} zones {zs} solo {r['solo']:4d} -> {entry.get(r['winner'], '-'):24s} {r['price']:6d} cust {r['customers']:5.0f} {r['outcome']:11s} final {fin[:5]} early {early[:4]} {'ME ' + str(mine) if mine else ''}")
