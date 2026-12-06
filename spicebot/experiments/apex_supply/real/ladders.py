# ruff: noqa  (one-off analysis script of the apex supply work; see docs/apex/supply.md)
"""ladders.py : supplier ladders of the four matches, market size and how full each supplier ran."""
import sys
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from load import MATCHES, Match, rows

for key in MATCHES:
    m = Match(key)
    sales = rows(key, "db/sales.csv")
    by_tick = {}
    dem = {}
    for r in sales:
        t = int(r["TICK"]); by_tick[t] = by_tick.get(t, 0) + int(r["ITEMS_SOLD"]); dem[t] = dem.get(t, 0) + int(r["ITEMS_DEMANDED"])
    T = max(by_tick)
    def avg(d, a, b):
        xs = [d.get(t, 0) for t in range(a, b + 1)]
        return sum(xs) / len(xs)
    print(f"\n=== {key} {MATCHES[key]}  teams {len(m.teams)}  ticks {T}  contracts {len(m.contracts)}")
    print(f"  units sold per tick: t1-10 {avg(by_tick,1,10):.0f}  t11-30 {avg(by_tick,11,30):.0f}  t31-60 {avg(by_tick,31,60):.0f}  t61-100 {avg(by_tick,61,100):.0f}  t101-300 {avg(by_tick,101,300):.0f}  t301-{T} {avg(by_tick,301,T):.0f}")
    print(f"  units demanded/tick: t1-10 {avg(dem,1,10):.0f}  t11-30 {avg(dem,11,30):.0f}  t31-60 {avg(dem,31,60):.0f}  t61-100 {avg(dem,61,100):.0f}  t101-300 {avg(dem,101,300):.0f}")
    # used capacity per supplier per tick, from the contracts (active during tick t+1 delivery: start <= t < last)
    used = {s: [0] * (T + 3) for s in m.sup}
    for c in m.contracts:
        if c.start is None:
            continue
        # holds capacity from the queue step of tick `start` until it is cancelled (decision after tick cancel) or expires (after the queue step of tick end)
        last = c.end if c.cancel is None else min(c.end, c.cancel)
        for t in range(c.start, min(last, T + 1) + 1):
            used[c.sup][t] += c.qty
    cum = 0
    print("  supplier        list   cap   cum.cap | mean used share of capacity t3-10 / t11-30 / t31-60 / t61-100 / t101-300 / t301-end | first tick >=97% full | delivered-unit share")
    tot_units = sum(c.qty * c.deliveries for c in m.contracts)
    for sid, (name, price, cap) in m.ladder():
        cum += cap
        def share(a, b):
            xs = [used[sid][t] for t in range(a, min(b, T) + 1)]
            return 100 * sum(xs) / (len(xs) * cap) if xs else 0
        full = next((t for t in range(1, T + 1) if used[sid][t] >= 0.97 * cap), None)
        units = sum(c.qty * c.deliveries for c in m.contracts if c.sup == sid)
        over = max(used[sid]) / cap
        print(f"  {sid:3d} {name:10s} {price:4d} {cap:6d} {cum:7d} | {share(3,10):4.0f}% {share(11,30):4.0f}% {share(31,60):4.0f}% {share(61,100):4.0f}% {share(101,300):4.0f}% {share(301,T):4.0f}% | {str(full):>5s} | {100*units/tot_units:5.1f}%   (peak {100*over:.0f}%)")
