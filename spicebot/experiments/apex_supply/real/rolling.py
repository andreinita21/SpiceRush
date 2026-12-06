# ruff: noqa  (one-off analysis script of the apex supply work; see docs/apex/supply.md)
"""rolling.py match [team ...]: how a team renews its contracts.

For every ACTIVE contract that ended (cancelled or run out): where is its successor?  "same decision, same supplier"
(renewal in place: cancel and re-sign at once), "1-2 ticks earlier" (the pre-ordered successor of a classic roll),
"later/none".  And what the renewal cost: deliveries missed at the store, successors that waited or died in the queue."""
import sys
from collections import defaultdict
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from load import Match

key = sys.argv[1]
m = Match(key)
teams = sys.argv[2:] or [t for t, r in sorted(m.rank.items(), key=lambda kv: kv[1])[:6]]
full = {sid for sid, (n, p, c) in m.sup.items() if p <= min(pp for _, pp, _ in m.sup.values()) + 1}
for team in teams:
    cs = [c for c in m.contracts if c.team == team]
    act = [c for c in cs if c.start is not None]
    by_tick_store = defaultdict(list)
    for c in cs:
        by_tick_store[(c.sub, c.store)].append(c)
    kinds = defaultdict(lambda: [0, 0])  # kind -> contracts, units
    succ_fate = defaultdict(lambda: [0, 0])
    when = defaultdict(int)
    for c in act:
        if c.cancel is not None and c.cancel < c.end:
            end_kind = f"cancelled {c.end - c.cancel} before end"
            t_end = c.cancel
        else:
            end_kind = "ran out"
            t_end = c.end
        when[end_kind] += 1
        if m.sup[c.sup][1] > min(p for _, p, _ in m.sup.values()) + 1:
            tier = "dear"
        else:
            tier = "cheap"
        same = [s for s in by_tick_store.get((t_end, c.store), []) if s.sup == c.sup and s.id != c.id]
        same_any = [s for s in by_tick_store.get((t_end, c.store), []) if s.id != c.id]
        early = [s for d in (1, 2) for s in by_tick_store.get((t_end - d, c.store), []) if s.id != c.id]
        if same:
            k = "in place (same decision, same supplier)"
            # fate of the successors signed in place at that supplier in that decision
            for s in same:
                f = "never" if s.start is None else ("on time" if s.wait == 0 else f"late")
                succ_fate[(tier, f)][0] += 1; succ_fate[(tier, f)][1] += s.qty
        elif same_any:
            k = "same decision, other supplier"
        elif early:
            k = "pre-ordered 1-2 ticks earlier"
        else:
            k = "no successor near"
        kinds[(tier, k)][0] += 1; kinds[(tier, k)][1] += c.qty
    print(f"\n{key} {team} (rank {m.rank[team]}): {len(cs)} contracts, {len(act)} activated; endings: " + ", ".join(f"{k}: {v}" for k, v in sorted(when.items(), key=lambda kv: -kv[1])[:5]))
    for (tier, k), (n, u) in sorted(kinds.items()):
        print(f"   {tier:5s} {k:42s} {n:4d} contracts {u:6d} units")
    # in-place successors: fate (note: several endings share the same successors; counted once per ending contract pairing)
    seen = set(); fate = defaultdict(lambda: [0, 0])
    for c in act:
        t_end = c.cancel if (c.cancel is not None and c.cancel < c.end) else c.end
        for s in by_tick_store.get((t_end, c.store), []):
            if s.sup == c.sup and s.id != c.id and s.id not in seen:
                seen.add(s.id)
                tier = "cheap" if c.sup in full else "dear"
                f = "never" if s.start is None else ("on time" if s.wait == 0 else f"late {min(s.wait, 3)}{'+' if s.wait >= 3 else ''}")
                fate[(tier, s.offer - m.sup[s.sup][1], f)][0] += 1; fate[(tier, s.offer - m.sup[s.sup][1], f)][1] += s.qty
    tot = defaultdict(int)
    for (tier, d, f), (n, u) in fate.items():
        tot[(tier, d)] += u
    print("   successors signed in place: " + "; ".join(f"{tier} +{d} {f}: {n} ({100*u/tot[(tier, d)]:.0f}% of units)" for (tier, d, f), (n, u) in sorted(fate.items())))
    # delivery gaps: per store, units delivered per tick vs the running level (ticks 30..450)
    stores = sorted({c.store for c in cs})
    for sid in stores:
        deliv = [0] * 502
        for c in act:
            if c.store != sid:
                continue
            for t in range(c.start + 1, min(c.last_active, 500) + 1):
                deliv[t] += c.qty
        import statistics
        window = deliv[60:451]
        med = statistics.median(window)
        low = sum(1 for x in window if x < 0.85 * med)
        lost = sum(max(0, med - x) for x in window) / max(1, med * len(window))
        print(f"   store {sid}: median delivery/tick {med:.0f} (t60-450); ticks under 85% of it: {low} of {len(window)}; shortfall vs median {100*lost:.1f}% of units")
