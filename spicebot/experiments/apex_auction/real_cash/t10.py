import sys, collections
sys.path.insert(0, "/tmp/claude-1000/s/884759033213/scratchpad/agentA")
from base import all_matches
from recon import recon
Ms = dict(all_matches())
RCs = {k: recon(M) for k, M in Ms.items()}
def early(k, team, T=14):
    M = Ms[k]; RC = RCs[k]; o = [x for x in M["T"] if x["team"] == team][0]
    tb = M["tbt"][team]
    print(f"--- {k} {team}: cash0 {o['cash0']:,} cl0 {o['cl0']:.0f} (potential demand at 1.5/cust: {1.5*o['cl0']:.0f}/tick) score {o['score']:,} rank {o['rank']}")
    B = float(o["cash0"])
    print("   t   cap.bal  cap.score  stock |  B(start)   prepaid  refunds  P(end)  | sold/dem  fill  price  rev   | contracts submitted this tick (q x p x d)")
    for t in range(0, T + 1):
        if t > 0: B = P + RC["rev"][team][t]
        pre = RC["pre"][team][t]; rf = RC["ref"][team][t + 1]
        P = B - pre + rf
        cap = tb.get(t)
        sold, dem, rev = RC["sold"][team][t], RC["dem"][team][t], RC["rev"][team][t]
        cons = [f"{c['q']}x{c['p']}x{c['d']}" + ("q" if c["s"] is None else (f"@{c['s']}" if c["s"] != t + 1 else "")) for c in RC["con"][team] if c["sub"] == t]
        print(f"  {t:2d} {cap['balance'] if cap else float('nan'):9.0f} {cap['score'] if cap else float('nan'):9.0f} {cap['stock'] if cap else -1:5d} | {B:9.0f} {pre:9.0f} {rf:7.0f} {P:8.0f} | {sold:4d}/{dem:4d} {sold/dem if dem else 0:5.0%} {rev/sold if sold else 0:5.1f} {rev:6.0f} | {' '.join(cons)[:110]}")
for k, t in (("g13", "Diana 1"), ("g7", "Stefan 2"), ("g7", "Clove House"), ("g13", "Bot 1"), ("g13", "Byte M3 Pro")):
    early(k, t)
