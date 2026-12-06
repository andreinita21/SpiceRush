# ruff: noqa  (one-off analysis script of the apex supply work; see docs/apex/supply.md)
"""replay.py match team [floor_price]: a leader's start-up against what other contract rules would have done
from the same cash in the same seat.

The seat: the demand pool the team's stores really faced tick by tick (seat.py), the reservation price, the
cheapest list price.  Supply in the model is ideal for every rule (each order activates at its first queue
step at the list price), the price clears the shelf (never below `floor`, the price the leader settled at),
contracts are ended one tick before their end when that pays.  The leader's own line is what really happened."""
import math
import statistics
import sys
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from seat import seat

RHO = 0.8


def jround(x):
    f = math.floor(x)
    return int(f) + 1 if (x - f) >= 0.5 else int(f)


def overhead(d, roll=True):
    return (d - 2 * RHO) / (d - 2) if roll and d >= 3 else d / (d - 1)


def tied(d, roll=True):
    n = d - 2 if roll and d >= 3 else d - 1
    return (2 * d + sum(d - i for i in range(1, n + 1))) / n


def simulate(policy, cash, pool_at, R, P, floor, ticks=100, dmax=50, share=0.7, min_qty=3, list_low=None):
    contracts = []
    stock = 0
    log = {}
    lengths = {}
    for tick in range(0, ticks):
        pool = pool_at(tick + 2)
        wanted = jround(pool * max(0.0, 1 - floor / R))
        contracts = [c for c in contracts if c["end"] > tick]
        for c in contracts:
            if c["start"] is not None and c["end"] - tick == 1 and c["d"] >= 3:
                cash += int(RHO * P * c["q"] * 2)
                c["dead"] = True
        contracts = [c for c in contracts if not c.get("dead")]
        pipeline = sum(c["q"] for c in contracts if c["end"] >= tick + 2 and not (c["d"] >= 3 and c["end"] == tick + 2))
        short = wanted - pipeline
        budget = int(cash * share)
        if short >= min_qty:
            capital = cash + sum(P * c["q"] * max(0, c["end"] - tick) for c in contracts)
            state = {"tick": tick, "cash": cash, "budget": budget, "short": short, "pool": pool, "wanted": wanted,
                     "pipeline": pipeline, "dmax": dmax, "capital": capital, "R": R, "P": P,
                     "flow": short + sum(c["q"] for c in contracts if c["end"] >= tick + 2)}
            d = policy(state)
            if d is not None:
                d = max(2, min(dmax, d))
                q = min(short, budget // (P * d))
                if q >= min_qty:
                    cash -= P * q * d
                    contracts.append({"q": q, "d": d, "start": None, "end": tick + d})
                    lengths.setdefault(tick, []).extend([d] * q)
        arriving = sum(c["q"] for c in contracts if c["start"] is not None and c["end"] >= tick + 1)
        have = stock + arriving
        price = None
        if have > 0:
            pool1 = pool_at(tick + 1)
            # the lowest whole price >= floor at which willing demand <= what is on the shelf
            price = max(floor, math.ceil(R * (1 - have / pool1) - 1e-9)) if pool1 > 0 else floor
            while jround(pool1 * max(0.0, 1 - price / R)) > have:
                price += 1
        t = tick + 1
        for c in contracts:
            if c["start"] is not None and c["start"] < t <= c["end"]:
                stock += c["q"]
        for c in contracts:
            if c["start"] is None:
                c["start"] = t
        sold = 0
        if price is not None:
            sold = min(stock, jround(pool_at(t) * max(0.0, 1 - price / R)))
            stock -= sold
            cash += sold * price
        value = sum(int(RHO * P * c["q"] * max(0, c["d"] - (t - c["start"]))) for c in contracts if c["end"] > t)
        log[t] = (cash, cash + stock * (list_low or P) + value, sold, price, stock)
    return log, lengths


def base_rule(state):
    """AdaptiveAgent._duration (margin-aware): the length that buys most value, each unit worth the reservation price."""
    best = None
    for d in range(3, state["dmax"] + 1):
        units = min(state["short"], state["budget"] // (state["P"] * d))
        key = (units * (state["R"] - state["P"] * overhead(d)), d)
        if best is None or key > best:
            best = key
    return best[1]


def growth_rule(state):
    """SupplyMixin._supply_growth_length: the length whose steady regime earns most with the capital at hand."""
    P, R, pool = state["P"], state["R"], state["pool"]
    wanted, K = state["flow"], state["capital"]
    longest = state["dmax"]
    if K >= P * tied(longest) * wanted:
        return base_rule(state) if False else longest_affordable(state)
    best = None
    for d in range(3, longest + 1):
        units = min(float(wanted), K / (P * tied(d)))
        key = (units * (R * (1 - units / pool) - P * overhead(d)), d)
        if best is None or key > best:
            best = key
    d = best[1]
    while d > 3 and state["budget"] // (P * d) < 3:
        d -= 1
    return d


def longest_affordable(state):
    d = state["budget"] // (state["P"] * max(1, state["short"]))
    return max(3, min(state["dmax"], d))


def fixed(d):
    return lambda state: d


def stages(state):
    """The schedule read off the leaders' contracts: 5 ticks to tick 10, 10 to tick 30, 25 to tick 60, then the longest."""
    t = state["tick"]
    cap = 5 if t <= 10 else 10 if t <= 30 else 25 if t <= 60 else state["dmax"]
    return max(3, min(cap, longest_affordable(state))) if False else cap


if __name__ == "__main__":
    key, team = sys.argv[1], sys.argv[2]
    floor = int(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[3] != "-" else None
    m, R, stores, per = seat(key, team)
    P = int(sys.argv[4]) if len(sys.argv) > 4 else min(p for _, p, _ in m.sup.values())
    tbt = m.teams_by_tick()[team]
    cash0 = int(tbt[0]["balance"])
    pools = {}
    prices = []
    for t in sorted(per):
        tot = 0; ok = True
        for sid in stores:
            dem, sold, rev = per[t].get(sid, (0, 0, 0))
            if sold and dem and rev / sold < R:
                tot += dem / (1 - (rev / sold) / R)
                if t >= 40:
                    prices.append(rev / sold)
            else:
                ok = False
        if ok:
            pools[t] = tot
    known = sorted(pools)
    def pool_at(t):
        if t in pools:
            return pools[t]
        later = [x for x in known if x >= t]
        return pools[later[0]] if later else pools[known[-1]]
    if floor is None:
        floor = int(statistics.median(prices[:120])) if prices else int(R / 2)
    cs = [c for c in m.contracts if c.team == team]
    print(f"\n=== {key} {team}: start cash {cash0:,}; R {R:.1f}; cheapest list {P}; pool t3 {pool_at(3):.0f} t30 {pool_at(30):.0f} t100 {pool_at(100):.0f}; settled price (floor) {floor}")
    def med_len(a, b):
        xs = []
        for c in cs:
            if a <= c.sub <= b:
                xs += [c.dur] * c.qty
        return statistics.median(xs) if xs else 0
    def actual(t):
        while t not in tbt and t > 0:
            t -= 1
        return tbt[t]
    units = lambda a, b: sum(c.qty * max(0, min(c.last_active, b) - max(c.start, a - 1)) for c in cs if c.start is not None)
    print(f"  {'rule':46s} wealth at t10      t20      t30      t60     t100 | units delivered t1-30 / t1-100 | median length signed t0-10 / 11-30 / 31-60 / 61-100")
    print(f"  {'the leader, as it really played':46s} " + " ".join(f"{int(actual(t)['score']):8,d}" for t in (10, 20, 30, 60, 100)) +
          f" | {units(1, 30):6d} / {units(1, 100):7d} | {med_len(0,10):.0f} / {med_len(11,30):.0f} / {med_len(31,60):.0f} / {med_len(61,100):.0f}")
    rules = [("enhanced_v3 length rule, 70% of cash per tick", base_rule, 0.7),
             ("growth length (this module), 70% of cash", growth_rule, 0.7),
             ("growth length (this module), 90% of cash", growth_rule, 0.9),
             ("growth length (this module), 100% of cash", growth_rule, 1.0),
             ("enhanced_v3 length rule, 100% of cash", base_rule, 1.0),
             ("fixed 3 ticks, 100%", fixed(3), 1.0), ("fixed 5 ticks, 100%", fixed(5), 1.0), ("fixed 8 ticks, 100%", fixed(8), 1.0),
             ("leaders' schedule 5/10/25/50 by tick, 90%", stages, 0.9),
             ("longest the cash buys (min 3), 100%", longest_affordable, 1.0)]
    for name, rule, share in rules:
        log, lengths = simulate(rule, cash0, pool_at, R, P, floor, share=share, list_low=P)
        def med(a, b):
            xs = [d for t, ds in lengths.items() if a <= t <= b for d in ds]
            return statistics.median(xs) if xs else 0
        sold = lambda a, b: sum(log[t][2] for t in range(a, b + 1))
        print(f"  {name:46s} " + " ".join(f"{log[t][1]:8,d}" for t in (10, 20, 30, 60, 100)) + f" | {sold(1, 30):6d} / {sold(1, 100):7d} | {med(0,10):.0f} / {med(11,30):.0f} / {med(31,60):.0f} / {med(61,100):.0f}")

    # What this module's rule would have signed in the leader's own state, decision by decision.
    print("  in the leader's own state at each of its signing decisions (capital = cash + prepaid value of live contracts):")
    rows_ = []
    for t in range(0, 101):
        if t not in tbt:
            continue
        signed = [c for c in cs if c.sub == t and c.qty >= 3]
        if sum(c.qty for c in signed) < 10:
            continue
        live = [c for c in cs if c.sub < t and (c.cancel is None or c.cancel >= t) and c.end > t]
        K = tbt[t]["balance"] + sum(c.offer * c.qty * (c.end - t) for c in live)
        flow = sum(c.qty for c in live if c.end >= t + 2 and not (c.cancel is not None and c.cancel <= t + 1)) + sum(c.qty for c in signed)
        state = {"tick": t, "cash": tbt[t]["balance"], "budget": int(tbt[t]["balance"] * 0.7), "short": sum(c.qty for c in signed), "pool": pool_at(t + 2),
                 "wanted": flow, "pipeline": 0, "dmax": 50, "capital": K, "R": R, "P": P, "flow": flow}
        theirs = statistics.median([c.dur for c in signed for _ in range(c.qty)])
        rows_.append((t, K, flow, theirs, growth_rule(state), base_rule(state)))
    for a, b in ((0, 5), (6, 10), (11, 20), (21, 30), (31, 45), (46, 60), (61, 100)):
        sel = [r for r in rows_ if a <= r[0] <= b]
        if sel:
            print(f"    t{a:3d}-{b:3d}: decisions {len(sel):2d}  capital {statistics.mean(r[1] for r in sel):9,.0f}  flow wanted {statistics.mean(r[2] for r in sel):5.0f}  length: leader {statistics.median(r[3] for r in sel):4.0f}   this module {statistics.median(r[4] for r in sel):4.0f}   enhanced_v3 {statistics.median(r[5] for r in sel):4.0f}")
