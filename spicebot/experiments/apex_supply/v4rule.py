# ruff: noqa  (analysis script of the apex supply work; see docs/apex/supply.md)
"""enhanced_v4's growth_start length rule (EnhancedV4Agent._duration) in the one-store start-up model of
startup.py, against this module's rule (growth_rule) and the base's: wealth at ticks 10/30/60/100."""
import startup as m

RHO = m.RHO


def v4_rule(dmin=3):
    def rule(state):
        P = m.P
        longest = state["dmax"]
        units_per_tick, budget = state["short"], state["budget"]
        whole = budget // (units_per_tick * P)
        if whole >= longest:
            return (longest, True)
        fp, demand, _ = m.free_plan(state["pool"], P * m.overhead(longest, True))
        wanted, at_ease, ceiling, coming = demand, fp, m.R, state["pipeline"]

        def sells_at(u):
            return ceiling - (ceiling - at_ease) * min(1.0, u / wanted)

        def irr(length, revenue):
            rolled = length >= 3
            last = length - 1 if rolled else length
            refund = 2 * RHO * P if rolled else 0.0
            paid = float(P * length)

            def back(v):
                return revenue * sum(v ** k for k in range(2, last + 1)) + refund * v ** last
            if back(1.0) <= paid:
                return -1.0
            lo, hi = 0.0, 1.0
            for _ in range(40):
                mid = (lo + hi) / 2
                if back(mid) < paid:
                    lo = mid
                else:
                    hi = mid
            return 1.0 / hi - 1.0

        def growth(length):
            units = min(units_per_tick, budget // (P * length))
            if units < 3:
                return (-1.0, length)
            revenue = (sells_at(coming + units) * (coming + units) - sells_at(coming) * coming) / units
            return (irr(length, revenue), length)
        best = max(range(dmin, longest + 1), key=growth)
        if growth(best)[0] <= 0:
            return (longest, True)
        return (max(best, min(whole, longest)), True)
    return rule


if __name__ == "__main__":
    for customers in (300, 420):
        pool = int(customers * 1.5)
        for cash in (5000, 8000, 15000, 25000):
            for name, pol in (("module", m.growth_rule()), ("v4", v4_rule()), ("base", m.base_rule)):
                log = m.simulate(pol, cash, pool, ticks=100)
                w = {t: wl for t, _, wl, *_ in log}
                print(f"{customers} cust, {cash:6,}: {name:7s} " + " ".join(f"t{t} {w[t]:9,}" for t in (10, 30, 60, 100)))
