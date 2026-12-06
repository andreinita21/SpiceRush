# ruff: noqa  (one-off analysis script of the pricing agent; see docs/apex/pricing.md, section on the zone attack)
"""A zone-mate that sells at its cost (the red team's dumper, game 13's "Bot 6") or a little above it
until its rating is at the top and then collects (the red team's predator), in the zone laboratory.
For each field: the best piecewise-constant path with foresight (what the rules allow against that
field), enhanced_v3, the plan, the plan with the exact reading, and two simple answers: the one-tick
best price ("give the zone up") and following the dumper down to our cost plus 5%.

    PYTHONPATH=src:. python -u experiments/apex_pricing/lab_dumper.py [--no-optimum]
"""
import math, sys
from arena.apex_pricing_lab import Lab, Fixed, Follower, Myopic, Policy, V3, compare

COST = 21  # the dumper's own unit cost (the lab's goods cost 20.17 to everybody)


class Predator(Policy):
    """hostile_predator: cost + 3% until its rating reaches 4.7, then its one-tick best price, back
    to the low price when its rating falls under 3.9."""

    def __init__(self) -> None:
        self.harvest = False

    def decide(self, ctx):
        if ctx.rating >= 4.7:
            self.harvest = True
        elif ctx.rating < 3.9:
            self.harvest = False
        return (ctx.myopic() if self.harvest else math.ceil(COST * 1.03)), True


class Floor(Policy):
    """Follow the zone down: just under the average, never under our cost plus 5%."""

    def decide(self, ctx):
        seen = ctx.average()
        low = math.ceil(ctx.lab.unit_cost * 1.05)
        return (max(low, math.floor(seen) - 1) if seen else 33), True


def spec(**s):
    return {"kind": "spicebot", "strategy": "apex_predator", "modules": ["pricing"], "set": s}


FIELDS = {
    "dumper + 2 at 33": ({1: (470, (1, 2, 3, 4))}, lambda: {2: Fixed(COST), 3: Fixed(33), 4: Fixed(33)}),
    "dumper + 2 followers": ({1: (470, (1, 2, 3, 4))}, lambda: {2: Fixed(COST), 3: Follower(), 4: Follower()}),
    "dumper alone with us": ({1: (470, (1, 2))}, lambda: {2: Fixed(COST)}),
    "predator + 2 at 33": ({1: (470, (1, 2, 3, 4))}, lambda: {2: Predator(), 3: Fixed(33), 4: Fixed(33)}),
    "dumper in 1 of 2 zones": ({1: (470, (1, 2, 3, 4)), 2: (470, (1, 12, 13, 14))},
                               lambda: {2: Fixed(COST), 3: Fixed(33), 4: Fixed(33), 12: Fixed(33), 13: Fixed(33), 14: Fixed(33)}),
}
ARMS = {
    "enhanced_v3": V3,
    "plan": spec(pricing_plan=True),
    "plan+exact w0.7+top": spec(pricing_plan=True, pricing_exact_reading=True, pricing_top_reading=True, pricing_value_weight=0.7),
    "give up (one-tick best)": Myopic(),
    "follow to cost+5%": Floor(),
}
optimum = "--no-optimum" not in sys.argv
for name, (zones, rivals) in FIELDS.items():
    lab = Lab(zones, 1, ticks=500)
    print(f"\n## {name}: unit cost {lab.unit_cost:.2f}, reservation {lab.reservation:.2f}", flush=True)
    compare(lab, rivals, ARMS, optimum=optimum)
