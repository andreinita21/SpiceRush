# ruff: noqa  (one-off analysis script of the apex supply work; see docs/apex/supply.md)
"""IRR per tick of one contract, by length, for a retail/offer price ratio m and refund share rho."""
def irr(flows):
    lo, hi = -0.5, 5.0
    f = lambda r: sum(cf / (1 + r) ** t for t, cf in flows)
    for _ in range(200):
        mid = (lo + hi) / 2
        if f(mid) > 0: lo = mid
        else: hi = mid
    return lo

def flows(D, m, rho, roll, k=0):
    """Signed at 0, waits k ticks; deliveries at k+2..D (expire) or k+2..D-1 (rolled, refund at D-1)."""
    out = [(0, -D)]
    last = D - 1 if roll else D
    for t in range(k + 2, last + 1):
        out.append((t, m))
    if roll:
        out.append((D - 1, rho * (k + 2)))
    return out

for rho in (0.8,):
    print("rho", rho)
    print("  D   " + "  ".join(f"m={m:>4}" for m in (1.3, 1.6, 2.0, 2.5, 3.0)))
    for D in (2, 3, 4, 5, 6, 7, 8, 10, 12, 15, 20, 30, 50):
        row = []
        for m in (1.3, 1.6, 2.0, 2.5, 3.0):
            a = irr(flows(D, m, rho, False))
            b = irr(flows(D, m, rho, True)) if D >= 3 else float("nan")
            row.append(f"{100*a:5.1f}/{100*b:5.1f}")
        print(f"  {D:2d}  " + "  ".join(row))
print("(expire / rolled), % per tick")
