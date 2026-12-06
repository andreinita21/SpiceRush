import sys, collections
sys.path.insert(0, "/tmp/claude-1000/s/884759033213/scratchpad/agentA")
from base import all_matches
from recon import recon
Ms = dict(all_matches())
RCs = {k: recon(M) for k, M in Ms.items()}
def early(k, team, ticks):
    M = Ms[k]; RC = RCs[k]; o = [x for x in M["T"] if x["team"] == team][0]
    tb = M["tbt"][team]
    print(f"--- {k} {team}: cash0 {o['cash0']:,} cl0 {o['cl0']:.0f} score {o['score']:,} rank {o['rank']}")
    B = float(o["cash0"]); P = None
    print("   t   cap.bal  cap.score  stock |  B(start)   prepaid  refunds  P(end)  | sold/dem   price  rev   | contracts submitted this tick (q x p x d; q=never started, @n=start tick)")
    for t in range(0, max(ticks) + 1):
        if t > 0: B = P + RC["rev"][team][t]
        pre = RC["pre"][team][t]; rf = RC["ref"][team][t + 1]
        P = B - pre + rf
        if t not in ticks: continue
        cap = tb.get(t)
        sold, dem, rev = RC["sold"][team][t], RC["dem"][team][t], RC["rev"][team][t]
        cons = [f"{c['q']}x{c['p']}x{c['d']}" + ("q" if c["s"] is None else (f"@{c['s']}" if c["s"] != t + 1 else "")) for c in RC["con"][team] if c["sub"] == t]
        print(f"  {t:3d} {cap['balance'] if cap else float('nan'):9.0f} {cap['score'] if cap else float('nan'):9.0f} {cap['stock'] if cap else -1:5d} | {B:9.0f} {pre:9.0f} {rf:7.0f} {P:8.0f} | {sold:4d}/{dem:4d} {rev/sold if sold else 0:5.1f} {rev:6.0f} | {' '.join(cons)[:100]}")
early("g7", "Stefan 2", list(range(0, 3)) + list(range(218, 240)))
early("g7", "Octabot", list(range(0, 13)) + [20, 30, 40, 60, 80, 100, 120, 150, 160, 180, 200])
