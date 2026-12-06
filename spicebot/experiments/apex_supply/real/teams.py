# ruff: noqa  (one-off analysis script of the apex supply work; see docs/apex/supply.md)
"""teams.py match [n_top]: the supply sheet of every team, with the same definitions as arena/supply_probe.py."""
import statistics
import sys
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from load import MATCHES, Match

key = sys.argv[1]
top = int(sys.argv[2]) if len(sys.argv) > 2 else 99
m = Match(key)
tbt = m.teams_by_tick()
cheapest = min(p for _, p, _ in m.sup.values())
tiers = sorted({p for _, p, _ in m.sup.values()})
print(f"=== {key}: ladder {[(p, c) for _, (n, p, c) in m.ladder()]}")
print("rank team             score     start$  | net/u  list/u offer/u ovh%  prem/u | share by list price " + " ".join(f"{p:>4d}" for p in tiers[:5]) + " | n   never late  qloss$  | med.len t0-10 11-30 31-60 61+ | cancelled: roll(1 before) earlier ranout | cash t10 t30 t60 t100")
for team, rank in sorted(m.rank.items(), key=lambda kv: kv[1])[:top]:
    cs = [c for c in m.contracts if c.team == team]
    if not cs:
        print(f"{rank:3d} {team[:16]:16s} {m.results[team]:9,d}  (no contracts)")
        continue
    units = sum(c.qty * c.deliveries for c in cs)
    net = sum(c.net for c in cs)
    listc = sum(m.sup[c.sup][1] * c.qty * c.deliveries for c in cs)
    offc = sum(c.offer * c.qty * c.deliveries for c in cs)
    by_tier = {p: sum(c.qty * c.deliveries for c in cs if m.sup[c.sup][1] == p) for p in tiers}
    never = [c for c in cs if c.start is None]
    late = [c for c in cs if c.start is not None and c.wait > 0]
    qloss = sum(c.net for c in never)
    def med(a, b):
        xs = []
        for c in cs:
            if a <= c.sub <= b:
                xs += [c.dur] * c.qty
        return statistics.median(xs) if xs else 0
    act = [c for c in cs if c.start is not None]
    roll = sum(1 for c in act if c.cancel is not None and c.cancel == c.end - 1)
    earlier = sum(1 for c in act if c.cancel is not None and c.cancel < c.end - 1)
    ranout = sum(1 for c in act if c.cancel is None or c.cancel >= c.end)
    bal = tbt.get(team, {})
    def cash(t):
        r = bal.get(t)
        return f"{r['balance']/1000:6.0f}k" if r else "     ?"
    start = bal.get(0, {}).get("balance")
    u = max(1, units)
    print(f"{rank:3d} {team[:16]:16s} {m.results[team]:9,d} {start if start is None else int(start):>8} | {net/u:6.2f} {listc/u:6.2f} {offc/u:6.2f} {100*(net/max(1,offc)-1):5.1f} {(offc-listc)/u:6.2f} | " +
          " ".join(f"{100*by_tier[p]/u:4.0f}" for p in tiers[:5]) + f" | {len(cs):4d} {len(never):4d} {len(late):4d} {qloss:8,.0f} | {med(0,10):4.0f} {med(11,30):4.0f} {med(31,60):4.0f} {med(61,600):4.0f} | {roll:4d} {earlier:4d} {ranout:4d} | {cash(10)} {cash(30)} {cash(60)} {cash(100)}")
