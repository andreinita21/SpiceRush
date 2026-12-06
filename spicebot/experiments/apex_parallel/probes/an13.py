"""How often does a round close on FALLBACK, who wins it, and at what share of the top bid? (recorded auctions, v3 in the focus seat)"""
import json, sys, statistics
from collections import defaultdict, Counter
for path in sys.argv[1:]:
    recs = json.load(open(path))
    n = fb = sold = 0; ratio = []; who = Counter(); skipped = Counter(); early_low = 0; lowwins = 0
    for rec in recs:
        entry = {t: v['entry'] for t, v in rec['teams'].items()}
        bids = defaultdict(list)
        for b in rec['log']:
            bids[b['store']].append(b)
        for r in rec['rounds']:
            n += 1
            if not r['winner']: continue
            sold += 1
            if r['outcome'] == 'FALLBACK':
                fb += 1
                ratio.append(r['price'] / r['high'] if r['high'] else 0)
                who[entry[r['winner']].split('#')[0]] += 1
                skipped[entry[r['leader']].split('#')[0] if r.get('leader') else '?'] += 1
    print(f"{path.split('/')[-1]:22s} rounds {n} sold {sold} fallback {fb} ({100 * fb / max(1, sold):.1f}% of sold; {fb / len(recs):.2f} per auction); price/top bid median {statistics.median(ratio) if ratio else 0:.2f}")
    print("     won by:", dict(who.most_common(6)))
    print("     leader skipped:", dict(skipped.most_common(6)))
