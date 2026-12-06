# ruff: noqa  (one-off analysis script of the pricing agent; see docs/apex/pricing.md, STATUS AT PAUSE)
"""Which demand formula reproduces the server's ITEMS_DEMANDED per zone?"""
import sys, math, collections
from arena.apex_pricing_real import load
from spicebot.rules.formulas import jround

for d in sys.argv[1:]:
    m = load(d)
    R = m.reservation
    stats = collections.Counter()
    diffs = collections.Counter()
    examples = []
    for tick in range(2, m.ticks + 1):
        for z, (pop, ids) in m.zones.items():
            owned = [s for s in ids if s in m.owner]
            prev = {s: m.rows[s].get(tick - 1) for s in owned}
            if any(r is None or r.rating is None for r in prev.values()):
                stats["skip_missing"] += 1
                continue
            total = sum(r.rating for r in prev.values())
            for s in owned:
                rec = m.by_zone.get(tick, {}).get(z, {}).get(s)
                row = m.rows[s].get(tick)
                if rec is None or row is None or row.price is None:
                    stats["norow"] += 1
                    continue
                cust = jround(pop * prev[s].rating / total)
                pool = jround(1.5 * cust)
                willing = min(jround(pool * max(0.0, 1 - row.price / R)), pool)
                stats["n"] += 1
                d_ = rec[1] - willing
                diffs[max(-3, min(3, d_))] += 1
                if d_ != 0 and len(examples) < 12:
                    examples.append((tick, z, s, m.owner[s], row.price, round(prev[s].rating, 3), round(total, 3), pop, cust, pool, willing, rec))
    print(m.name, dict(stats), dict(sorted(diffs.items())))
    for e in examples:
        print("   ", e)
