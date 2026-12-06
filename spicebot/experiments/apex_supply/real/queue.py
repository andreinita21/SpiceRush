# ruff: noqa  (one-off analysis script of the apex supply work; see docs/apex/supply.md)
"""queue.py: at the suppliers that ran full, (a) on-time rate by premium and piece size, (b) the hazard of a
request that missed its first queue step, (c) what was the lowest offer served / highest offer left out per queue step."""
import sys
from collections import defaultdict
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from load import MATCHES, Match

FULL = {"g7": [2, 3], "g12": [2, 3], "g13": [11, 14], "g17": [40, 38, 41]}
def bucket(q):
    return "1-5" if q <= 5 else "6-12" if q <= 12 else "13-20" if q <= 20 else "21-40" if q <= 40 else "41-80" if q <= 80 else "81+"
BUCKETS = ["1-5", "6-12", "13-20", "21-40", "41-80", "81+"]

for key in (sys.argv[1:] or list(MATCHES)):
    m = Match(key)
    T = 500
    print(f"\n=== {key}")
    for sid in FULL[key]:
        name, price, cap = m.sup[sid]
        cs = [c for c in m.contracts if c.sup == sid and c.sub is not None and 3 <= c.sub <= 450]
        print(f"  supplier {sid} list {price} cap {cap}: requests signed in ticks 3-450: {len(cs)}")
        # (a) by premium and size
        for d in (0, 1, 2, 3):
            row = []
            for b in BUCKETS:
                xs = [c for c in cs if c.offer - price == d and bucket(c.qty) == b]
                if len(xs) < 5:
                    row.append(f"{b}: n={len(xs)}")
                    continue
                on = sum(1 for c in xs if c.start is not None and c.wait == 0)
                late = sum(1 for c in xs if c.start is not None and c.wait > 0)
                row.append(f"{b}: n={len(xs)} on {100*on/len(xs):.0f}% late {100*late/len(xs):.0f}%")
            print(f"    +{d} by piece size | " + " | ".join(row))
        # (b) hazard: among requests still queued before step k+1 (k = steps already missed), share activated at that step
        for d in (0, 1, 2):
            xs = [c for c in cs if c.offer - price == d]
            out = []
            for k in range(0, 6):
                step = lambda c: c.sub + 1 + k
                at_risk = [c for c in xs if (c.start is None or c.start >= step(c)) and (c.cancel is None or c.cancel >= step(c)) and c.end > step(c)]
                got = [c for c in at_risk if c.start == step(c)]
                gone = [c for c in at_risk if c.start is None and c.cancel is not None and c.cancel == step(c)]
                if len(at_risk) >= 5:
                    out.append(f"k={k}: {100*len(got)/len(at_risk):.0f}% of {len(at_risk)} (then cancelled by owner {100*len(gone)/len(at_risk):.0f}%)")
            print(f"    +{d} hazard per queue step | " + " | ".join(out))
        # (c) per queue step: lowest offer served, highest offer left waiting
        served_min = defaultdict(int); left_max = defaultdict(int); steps = 0; contested = 0
        need = defaultdict(int)
        for t in range(4, 451):
            inq = [c for c in m.contracts if c.sup == sid and c.sub is not None and c.sub <= t - 1 and (c.start is None or c.start >= t) and (c.cancel is None or c.cancel >= t) and c.end > t]
            if not inq:
                continue
            steps += 1
            got = [c for c in inq if c.start == t]
            left = [c for c in inq if c.start != t]
            if left:
                contested += 1
                # the lowest offer that would have been served for sure: one more than the highest offer left out (or equal if older...)
                need[max(c.offer for c in left) - price + 1] += 1
            if got:
                served_min[min(c.offer for c in got) - price] += 1
            else:
                served_min["none"] += 1
        print(f"    queue steps with requests {steps}, with somebody left waiting {contested} ({100*contested/max(1,steps):.0f}%)")
        print(f"    lowest premium served at a step: " + " ".join(f"{k}:{v}" for k, v in sorted(served_min.items(), key=lambda kv: str(kv[0]))))
        print(f"    premium that outbids everybody left waiting (contested steps): " + " ".join(f"+{k}:{v}" for k, v in sorted(need.items())))
