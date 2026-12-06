# ruff: noqa  (one-off analysis script of the apex supply work; see docs/apex/supply.md)
"""timeline.py match team [first] [last]: tick by tick, what a team's cash, contracts, deliveries and prices were."""
import sys
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from load import Match

key, team = sys.argv[1], sys.argv[2]
first = int(sys.argv[3]) if len(sys.argv) > 3 else 0
last = int(sys.argv[4]) if len(sys.argv) > 4 else 40
m = Match(key)
tbt = m.teams_by_tick()[team]
sbt = m.stores_by_tick()
mine = [sid for sid, by in sbt.items() if any(r["owner"] == team for r in by.values())]
cs = [c for c in m.contracts if c.team == team]
print(f"{key} {team}: rank {m.rank[team]} score {m.results[team]:,}; stores {mine}; ladder {[(sid, p, c) for sid, (n, p, c) in m.ladder()]}")
for t in range(first, last + 1):
    r = tbt.get(t)
    if r is None:
        continue
    deliv = sum(c.qty for c in cs if c.start is not None and c.start < t <= c.last_active)
    live_q = sum(c.qty for c in cs if c.start is not None and c.start <= t and c.last_active > t)
    queued = sum(c.qty for c in cs if c.sub <= t and (c.start is None or c.start > t) and (c.cancel is None or c.cancel > t) and c.end > t)
    locked = sum(c.offer * c.qty * (c.end - t) for c in cs if c.sub <= t and (c.cancel is None or c.cancel > t) and c.end > t)
    stores = []
    for sid in mine:
        s = sbt[sid].get(t)
        if s is None:
            continue
        price = s["price"]
        stores.append(f"[{sid}: p={'-' if price is None or price > 9999 else int(price)} sold={'' if s['sold'] is None else int(s['sold'])}/{'' if s['demanded'] is None else int(s['demanded'])} stock={int(s['stock_after_tick'] or 0)} r={s['rating']:.2f}]")
    signed = [c for c in cs if c.sub == t]
    cancelled = [c for c in cs if c.cancel == t]
    sg = " ".join(f"s{c.sup}:{c.qty}x{c.dur}@{c.offer}" + ("" if c.start is not None and c.wait == 0 else (f"(late{c.wait})" if c.start is not None else "(never)")) for c in signed)
    cg = " ".join(f"s{c.sup}:{c.qty}" + ("q" if c.start is None or c.start > t else f"(end{c.end})") for c in cancelled)
    print(f"t{t:3d} cash {int(r['balance']):8,d} score {int(r['score']):9,d} rev {int(r['total_revenue']):9,d} deliv {deliv:4d} active {live_q:4d} queued {queued:4d} locked {locked:8,d} " + " ".join(stores) + (f" | SIGN {sg}" if sg else "") + (f" | CANCEL {cg}" if cg else ""))
