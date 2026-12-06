"""Hindsight best response: with every rival bid known, the best pair of stores 100k could have bought."""
import json, sys, statistics, itertools
from collections import defaultdict
recs = json.load(open(sys.argv[1]))
budget = int(sys.argv[2]) if len(sys.argv) > 2 else 94000
out = defaultdict(list)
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
    owner = {r['store']: r['winner'] for r in rec['rounds']}
    lot = {r['store']: r['lot'] for r in rec['rounds']}
    stores = list(owner)
    def customers(mine):
        tot = 0.0
        for z in {z for s in mine for z in zones_of[s]}:
            ours = sum(1 for s in zstores[z] if s in mine)
            others = sum(1 for s in zstores[z] if s not in mine and owner.get(s) not in (None, focus))
            tot += pop[z] * ours / (ours + others)
        return tot
    price = {s: rival_max[s] + 1 for s in stores}
    best = (0.0, None, 0)
    singles = sorted(stores, key=lambda s: -customers({s}))
    for a, b in itertools.combinations(stores, 2):
        cost = price[a] + price[b]
        if cost > budget: continue
        c = customers({a, b})
        if c > best[0]: best = (c, (a, b), cost)
    c, pair, cost = best
    actual = rec['teams'][focus]
    out['best'].append(c); out['cost'].append(cost)
    out['types'].append(sum(len(zones_of[s]) for s in pair) - 2)
    out['unbid'].append(sum(1 for s in pair if rival_max[s] == 0))
    out['samelot'].append(1 if lot[pair[0]] == lot[pair[1]] else 0)
    out['actual'].append(actual['customers']); out['paid'].append(actual['paid'])
    # the best with near-free stores only (price <= 1000 each)
    cheap = [s for s in stores if price[s] <= 1000]
    bc = max((customers({a, b}) for a, b in itertools.combinations(cheap, 2)), default=0.0)
    out['cheapbest'].append(bc)
    # best single store affordable, and best exclusive-zone single
    out['single'].append(max(customers({s}) for s in stores if price[s] <= budget))
m = lambda v: statistics.fmean(v)
print(f"games {len(recs)}: actual v3 {m(out['actual']):.0f} cust paid {m(out['paid']):.0f} | hindsight best pair {m(out['best']):.0f} cust for {m(out['cost']):.0f} "
      f"(two-zone stores in pair {m(out['types']):.2f}, unbid stores in pair {m(out['unbid']):.2f}, same lot {m(out['samelot']):.2f}) | best pair of stores costing <=1000 each: {m(out['cheapbest']):.0f} | best single {m(out['single']):.0f}")
