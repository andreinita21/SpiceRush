"""Quick economics study with the validated formulas (default parameters). Analysis only."""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
OUT_DIR = os.path.join(HERE, "results")
import math, sys
sys.path.insert(0, HERE)
from engine_ref import jround

DPC, K, W = 1.5, 3.0, 153 / 7          # demand/customer, elasticity k, avg wholesale (default map)
R = K * W                               # reservation price 65.57
TGT, REW, PEN, RDS, RMIN, RMAX = 0.8, 0.02, 0.05, 0.05, 0.5, 5.0

def run(pop, prices, T, cost, r0=3.0, supply=None):
    """n stores in one zone, static prices, unlimited (or capped) stock. Returns profit per store, final ratings."""
    n = len(prices); r = [r0] * n; profit = [0.0] * n
    for _ in range(T):
        tot = sum(r)
        cust = [jround(pop * x / tot) for x in r]
        pool = [jround(c * DPC) for c in cust]
        will = [jround(pl * max(0.0, 1 - p / R)) for pl, p in zip(pool, prices)]
        sold = [w if supply is None else min(w, supply[i]) for i, w in enumerate(will)]
        for i in range(n):
            profit[i] += sold[i] * (prices[i] - cost)
        sellers = [i for i in range(n) if sold[i] > 0]
        avg = sum(sold[i] * prices[i] for i in sellers) / sum(sold[i] for i in sellers) if len(sellers) >= 2 else None
        for i in range(n):
            f = 0.0
            if will[i] > 0:
                ff = sold[i] / will[i]
                f = (ff - TGT) * REW if ff >= TGT else -(TGT - ff) * PEN
            pd = (avg - prices[i]) / avg * RDS if (avg and sold[i] > 0) else 0.0
            r[i] = min(RMAX, max(RMIN, r[i] + f + pd))
    return profit, r

cost = 20.4
pstar = (R + cost) / 2
print(f"reservation R={R:.2f}  myopic optimum p*={(R+cost)/2:.1f}  revenue-max R/2={R/2:.1f}  profit/customer/tick at p*={DPC*(R-cost)**2/(4*R):.2f}")
print("\n[1] Monopoly zone pop=335: profit/tick by price")
for p in (30, 36, 40, 43, 46, 50):
    pr, _ = run(335, [p], 1, cost); print(f"   p={p}: {pr[0]:.0f}/tick")
print("\n[2] Duopoly (pop 400), rival fixed at 43: our cumulative profit by our price and horizon T (k credits)")
Ts = (50, 150, 300, 600, 1800)
print("   our p  " + "".join(f"T={t:<8}" for t in Ts))
for p in (24, 27, 30, 33, 36, 39, 41, 43, 46):
    row = [run(400, [p, 43], T, cost)[0][0] / 1000 for T in Ts]
    print(f"   {p:<6} " + "".join(f"{v:<10.0f}" for v in row))
print("\n[3] Symmetric equilibrium price by best-response iteration (static prices, grid 21..50)")
grid = list(range(21, 51))
for n, pop in ((2, 400), (4, 400)):
    for T in Ts:
        p = 43
        for _ in range(12):
            best = max(grid, key=lambda q: run(pop, [q] + [p] * (n - 1), T, cost)[0][0])
            if best == p: break
            p = best
        eq = run(pop, [p] * n, T, cost)[0][0]
        mono_share = run(pop, [43] * n, T, cost)[0][0]
        print(f"   n={n} T={T:<5} eq price≈{p}  profit/store={eq/1000:.0f}k  (if all stayed at 43: {mono_share/1000:.0f}k)")
print("\n[4] vs a starved rival (reference-bot style: 10 units/tick at price 27), pop 400, we price p with full stock")
for T in (50, 300, 1800):
    best = max(((run(400, [q, 27], T, cost, supply=[10**9, 10])[0][0], q) for q in grid))
    pr, r = run(400, [best[1], 27], T, cost, supply=[10**9, 10])
    print(f"   T={T}: best p={best[1]} profit={best[0]/1000:.0f}k final ratings us={r[0]:.2f} rival={r[1]:.2f}")
print("\n[5] Stock-out cost: rating after T ticks with 0% fulfilment vs 100% (no price effect)")
for T in (10, 25, 50, 100):
    print(f"   T={T}: 0%→{max(RMIN, 3 - 0.04*T):.2f}   100%→{min(RMAX, 3 + 0.004*T):.2f}")
print("\n[6] Supply overhead (per delivered unit) by contract duration D: run-to-expiry D/(D-1) vs cancel-one-tick-early (D-1.6)/(D-2)")
for D in (2, 3, 4, 5, 10, 30, 180):
    a = D / (D - 1); b = (D - 1.6) / (D - 2) if D > 2 else float('nan')
    print(f"   D={D:<4} expire={a:.4f}  cancel-early={b:.4f}")
