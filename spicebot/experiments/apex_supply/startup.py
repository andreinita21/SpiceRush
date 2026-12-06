# ruff: noqa  (one-off analysis script of the apex supply work; see docs/apex/supply.md)
"""Start-up with little cash: which (quantity, duration) policy grows capital fastest?

A one-store world with the game's exact contract arithmetic (pay D ticks up front, activate one tick
after signing, deliver from the tick after that, refund 80% of the ticks left on the refund clock),
one supplier with room, a linear demand curve and the clearing price. No rivals, no rating: this
isolates the cash dynamics. Wealth = cash + stock at list + refund value of live contracts.
"""
import math
import sys

R = 62.0          # reservation price (3 x mean list price on Sunday40)
P = 19            # offer price
RHO = 0.8         # share of the unused ticks refunded


def willing(pool, price):
    return max(0, int(math.floor(pool * max(0.0, 1 - price / R) + 0.5)))


def clearing(pool, stock, floor):
    """Lowest whole price >= floor at which willing demand <= stock."""
    lo, hi = floor, int(R) + 1
    while lo < hi:
        mid = (lo + hi) // 2
        if willing(pool, mid) <= stock:
            hi = mid
        else:
            lo = mid + 1
    return lo


def overhead(d, roll):
    if roll and d >= 3:
        return (d - 2 * RHO) / (d - 2)
    return d / (d - 1)


def free_plan(pool, cost):
    best = (0, 0, 0.0)
    for price in range(max(1, math.ceil(cost)), int(R) + 1):
        u = willing(pool, price)
        prof = u * (price - cost)
        if prof > best[2] + 1e-9:
            best = (price, u, prof)
    return best


def simulate(policy, cash, pool, ticks=100, dmax=50, share=0.7, roll_min=3, verbose=False, price_floor=None):
    """policy(state) -> duration for this tick's order (None = no order)."""
    contracts = []  # dict(q, d, signed, start, end)
    stock = 0
    tick = 0
    log = []
    while tick < ticks:
        # ---- decision point after `tick`
        live = [c for c in contracts if c["end"] > tick or (c["end"] == tick and False)]
        contracts = live
        cost = P * overhead(dmax, True)
        fp, demand, _ = free_plan(pool, cost)
        # roll: cancel a contract one tick before its end if rolling pays and stock covers
        arriving = sum(c["q"] for c in contracts if c["start"] is not None and c["end"] >= tick + 1)
        for c in sorted(contracts, key=lambda c: c["q"]):
            if c["start"] is None or c["end"] - tick != 1 or not c["roll"]:
                continue
            if stock + arriving - c["q"] >= demand * 0.92 or True:
                # refund
                remaining = max(0, c["d"] - (tick - c["start"]))
                cash += int(RHO * P * c["q"] * remaining)
                c["dead"] = True
                arriving -= c["q"]
        contracts = [c for c in contracts if not c.get("dead")]
        pipeline = sum(c["q"] for c in contracts if c["end"] >= tick + 2 and not (c["roll"] and c["end"] == tick + 2))
        wanted = demand
        short = wanted - pipeline
        budget = int(cash * share)
        if short >= 3:
            state = {"tick": tick, "cash": cash, "budget": budget, "short": short, "pool": pool, "demand": demand,
                     "pipeline": pipeline, "dmax": dmax, "capital": cash + sum(P * c["q"] * max(0, c["end"] - tick) for c in contracts)}
            choice = policy(state)
            if choice is not None:
                d, roll = choice
                d = max(2, min(dmax, d))
                q = min(short, budget // (P * d))
                if q >= 3:
                    cash -= P * q * d
                    contracts.append({"q": q, "d": d, "signed": tick, "start": None, "end": tick + d, "roll": roll and d >= roll_min})
        # price for next tick
        arriving = sum(c["q"] for c in contracts if c["start"] is not None and c["end"] >= tick + 1)
        stock_next = stock + arriving
        if stock_next > 0:
            price = clearing(pool, stock_next, fp if price_floor is None else price_floor)
        else:
            price = None
        # ---- the tick
        tick += 1
        for c in contracts:
            if c["start"] is not None and c["start"] < tick <= c["end"]:
                stock += c["q"]
        for c in contracts:
            if c["start"] is None:
                c["start"] = tick
        sold = 0
        if price is not None:
            sold = min(stock, willing(pool, price))
            stock -= sold
            cash += sold * price
        value = sum(int(RHO * P * c["q"] * max(0, c["d"] - (tick - c["start"]))) for c in contracts if c["end"] > tick)
        wealth = cash + stock * 18 + value
        log.append((tick, cash, wealth, sold, price, stock, len(contracts)))
        if verbose and (tick <= 12 or tick % 10 == 0):
            print(f"   t{tick:3d} cash {cash:8,d} wealth {wealth:8,d} sold {sold:4d} @ {price} stock {stock:4d} contracts {[(c['q'], c['d']) for c in contracts]}")
    return log


def base_rule(state):
    """AdaptiveAgent._duration with margin_aware_duration: units x (reservation - cost), shortest wins ties... longest."""
    best = None
    for d in range(3, state["dmax"] + 1):
        units = min(state["short"], state["budget"] // ((P) * d))
        val = units * (R - P * overhead(d, True))
        key = (val, d)
        if best is None or key > best[0]:
            best = (key, d)
    return (best[1], True)


def fixed(d, roll=True):
    return lambda state: (d, roll)


def longest_affordable(dmin, roll=True):
    def rule(state):
        d = state["budget"] // (P * state["short"]) if state["short"] > 0 else state["dmax"]
        return (max(dmin, min(state["dmax"], d)), roll)
    return rule


def growth_rule(roll_short=True, dmin=3):
    """Pick the length whose steady-state regime earns most per tick with the capital we have."""
    def rule(state):
        pool, K = state["pool"], state["capital"]
        best = None
        for d in range(dmin, state["dmax"] + 1):
            for roll in ((True, False) if d >= 3 else (False,)):
                if roll and not roll_short and d < 6:
                    continue
                if roll:
                    kappa = (d + 2) * (d - 1) / (2 * (d - 2))
                else:
                    kappa = d * (d + 1) / (2 * (d - 1))
                q = min(state["demand"], K / (P * kappa))
                price = max(R * (1 - q / pool), 0)
                prof = q * (price - P * overhead(d, roll))
                key = (prof, d)
                if best is None or key > best[0]:
                    best = (key, d, roll)
        return (best[1], best[2])
    return rule


def marginal_rule(dmin=3):
    """Pick the length that maximises this tick's purchase value: units x (clearing price - unit cost),
    the price being the one that clears pipeline + units."""
    def rule(state):
        pool = state["pool"]
        best = None
        for d in range(dmin, state["dmax"] + 1):
            units = min(state["short"], state["budget"] // (P * d))
            total = state["pipeline"] + units
            price = R * (1 - total / pool)
            val = units * (price - P * overhead(d, True))
            key = (val, d)
            if best is None or key > best[0]:
                best = (key, d)
        return (best[1], True)
    return rule


if __name__ == "__main__":
    customers = int(sys.argv[1]) if len(sys.argv) > 1 else 390
    pool = int(customers * 1.5)
    policies = {
        "base (adaptive._duration)": base_rule,
        "fixed 3 rolled": fixed(3), "fixed 3 expire": fixed(3, False),
        "fixed 4 rolled": fixed(4), "fixed 4 expire": fixed(4, False),
        "fixed 5 rolled": fixed(5), "fixed 5 expire": fixed(5, False),
        "fixed 6 rolled": fixed(6), "fixed 8 rolled": fixed(8), "fixed 10 rolled": fixed(10),
        "fixed 15 rolled": fixed(15), "fixed 25 rolled": fixed(25), "fixed 50 rolled": fixed(50),
        "longest affordable (min 3)": longest_affordable(3),
        "longest affordable (min 5)": longest_affordable(5),
        "longest affordable (min 8)": longest_affordable(8),
        "growth regime": growth_rule(),
        "growth regime, no roll below 6": growth_rule(roll_short=False),
        "marginal (clearing price)": marginal_rule(),
        "marginal, min 5": marginal_rule(5),
    }
    for cash in (5_000, 12_700, 25_000, 43_000):
        print(f"\nstart cash {cash:,}, {customers} customers (pool {pool}); wealth at ticks 10/20/30/60/100, cash at 100")
        rows = []
        for name, pol in policies.items():
            log = simulate(pol, cash, pool)
            w = {t: wl for t, _, wl, *_ in log}
            c = {t: ca for t, ca, *_ in log}
            rows.append((w[100], name, w, c))
        for _, name, w, c in sorted(rows, reverse=True):
            print(f"  {name:32s} " + " ".join(f"{w[t]:9,d}" for t in (10, 20, 30, 60, 100)) + f"   cash100 {c[100]:9,d}")
