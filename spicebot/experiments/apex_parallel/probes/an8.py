import json, sys, statistics
from collections import defaultdict
recs = json.load(open(sys.argv[1]))
# per entry: early bids per game, their amounts; final bids on led rounds vs unbid rounds
d = defaultdict(lambda: defaultdict(list))
for rec in recs:
    entry = {t: v['entry'] for t, v in rec['teams'].items()}
    cnt = defaultdict(lambda: [0, 0, 0, 0])
    for b in rec['log']:
        e = entry[b['team']]
        if b['final']:
            cnt[b['team']][1] += 1
            if b['leader'] is not None:
                cnt[b['team']][2] += 1
                d[e]['overbid_ratio'].append(b['amount'] / max(1, b['high']))
            d[e]['final_amt'].append(b['amount'])
        else:
            cnt[b['team']][0] += 1
            d[e]['early_amt'].append(b['amount'])
    for t, e in entry.items():
        d[e]['early'].append(cnt[t][0]); d[e]['final'].append(cnt[t][1]); d[e]['final_on_led'].append(cnt[t][2])
m = lambda v: statistics.fmean(v) if v else float('nan')
med = lambda v: statistics.median(v) if v else float('nan')
print(f"{'entry':28s} early/g final/g onled/g  early_amt(med)  final_amt(med) overbid(med)")
for e, v in sorted(d.items(), key=lambda kv: -m(kv[1]['early'])):
    print(f"{e:28s} {m(v['early']):6.2f} {m(v['final']):6.2f} {m(v['final_on_led']):6.2f} {med(v['early_amt']):12.0f} {med(v['final_amt']):12.0f} {med(v['overbid_ratio']):8.2f}")
