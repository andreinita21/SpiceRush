"""Lab: one seat of one real auction, round by round. usage: rtrace.py game13 "Byte M3 Pro" spec_json [lag]"""
import sys, json
sys.path.insert(0, "experiments")
import auction_replay as R
import portfolio, rreplay_names
from arena.core import base_settings
R.build_agent = portfolio.wrap(R.build_agent)
m = next(x for x in rreplay_names.MATCHES if sys.argv[1] in x)
ex = R.Export("battles/exports/" + m)
spec = json.loads(sys.argv[3])
lag = float(sys.argv[4]) if len(sys.argv) > 4 else 0.45
r = R.replay(ex, sys.argv[2], spec, dict(base_settings().strategy), lag=lag, arrive=0.12, trace=True)
for line in r["log"]:
    mark = "WON" if line["winner"] == sys.argv[2] else ""
    print(f"r{line['round']:2d} {line['store'].split()[-1]:>4s} q{line['quality']:4d} visible {line['visible']:6d} ours {line['ours']:6d} rival_final {line['rival_final']:6d} {str(line['winner'])[:14]:14s} {line['price']:6d} {mark}")
print(r["stores"], r["paid"], round(r["customers"]), r["bought"])
