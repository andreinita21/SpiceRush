# ruff: noqa  (one-off analysis script of the apex supply work; see docs/apex/supply.md)
"""premium.py [match ...]: what an offer bought at each supplier, period by period.

For every contract request: offer minus list ("premium"), whether it took capacity at its first queue
step (on time), later (late, with the ticks waited) or never.  A request is a "renewal in place" when the
same team freed capacity at that supplier in the same decision (a contract of its own there cancelled at
tick == submitted tick, or expiring at tick submitted+1... no: only cancel counts), "fresh" otherwise."""
import sys
from collections import defaultdict
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from load import MATCHES, Match

PERIODS = [(0, 10), (11, 30), (31, 60), (61, 100), (101, 300), (301, 600)]
def period(t):
    for a, b in PERIODS:
        if a <= t <= b:
            return f"{a}-{b}"
    return "?"

for key in (sys.argv[1:] or list(MATCHES)):
    m = Match(key)
    print(f"\n=== {key}")
    freed = defaultdict(int)  # (team, supplier, tick) -> units of its own ACTIVE contracts cancelled in that decision
    for c in m.contracts:
        if c.cancel is not None and c.start is not None and c.start <= c.cancel:
            freed[(c.team, c.sup, c.cancel)] += c.qty
    tab = defaultdict(lambda: [0, 0, 0, 0, 0, 0])  # (sup, period, kind, premium) -> n, units, on_time_units, late_units, never_units, wait_sum(contracts late)
    for c in m.contracts:
        if c.sub is None:
            continue
        name, price, cap = m.sup[c.sup]
        kind = "renewal" if freed.get((c.team, c.sup, c.sub), 0) > 0 else "fresh"
        k = (c.sup, period(c.sub), kind, c.offer - price)
        row = tab[k]
        row[0] += 1; row[1] += c.qty
        if c.start is None:
            row[4] += c.qty
        elif c.wait == 0:
            row[2] += c.qty
        else:
            row[3] += c.qty; row[5] += c.wait
    for sid, (name, price, cap) in m.ladder():
        keys = [k for k in tab if k[0] == sid]
        if not keys:
            continue
        print(f"  supplier {sid} {name} list {price} cap {cap}")
        for kind in ("fresh", "renewal"):
            for a, b in PERIODS:
                p = f"{a}-{b}"
                prem = sorted({k[3] for k in keys if k[1] == p and k[2] == kind})
                if not prem:
                    continue
                cells = []
                for d in prem:
                    n, units, on, late, never, wsum = tab[(sid, p, kind, d)]
                    nl = sum(1 for c in m.contracts if c.sup == sid and period(c.sub) == p and c.offer - price == d and c.start is not None and c.wait > 0
                             and (("renewal" if freed.get((c.team, c.sup, c.sub), 0) > 0 else "fresh") == kind))
                    cells.append(f"{d:+d}: n={n} u={units} on {100*on/units:.0f}% late {100*late/units:.0f}%" + (f"(w{wsum/nl:.1f})" if nl else "") + f" never {100*never/units:.0f}%")
                print(f"    {kind:7s} t{p:8s} " + " | ".join(cells))
