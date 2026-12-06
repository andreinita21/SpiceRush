# ruff: noqa  (one-off analysis script of the pricing agent; see docs/apex/pricing.md)
"""Is the leaders' path a best response? The leaders' rule of the practice games (a fixed low price
until the rating is at the top, then the dearest price that holds it) in OUR seat of the zone
laboratory, against the same fields as lab_table.py; profit against enhanced_v3 in that seat."""
import contextlib, io, sys
from arena.apex_pricing_lab import Investor, Lab, Leader, V3, _field, compare, real_zone


PLAN = {"kind": "spicebot", "strategy": "apex_predator", "modules": ["pricing"], "set": {"pricing_plan": True}}
ARMS = {"plan": lambda: PLAN, "leader27": lambda: Leader(27), "leader29": lambda: Leader(29),
        "leader31": lambda: Leader(31), "leader33": lambda: Leader(33), "investor": Investor}
FIELDS = sys.argv[1].split(",") if len(sys.argv) > 1 else [
    "fixed33", "leader31", "followers", "mixed", "attack28", "fixed38", "myopic", "v3", "investors", "real:zone10",
    "real:zone3_7", "followers:two", "mixed:two"]
print("field".ljust(16) + "v3 profit".rjust(11) + "".join(n.rjust(11) for n in ARMS), flush=True)
tot = {n: [] for n in ARMS}
for f in FIELDS:
    row = {}
    for name, make in [("v3", lambda: V3)] + list(ARMS.items()):
        with contextlib.redirect_stdout(io.StringIO()):
            if f.startswith("real:"):
                lab, rivals, ratings, own = real_zone(f[5:])
                out = compare(lab, lambda rivals=rivals: rivals, {name: make()}, optimum=False, exogenous=ratings)
            else:
                kind, _, opt = f.partition(":")
                ids = [2, 3, 4]
                zones = {1: (470, (1, *ids))}
                if opt == "two":
                    zones[2] = (470, (1, 12, 13, 14)); ids = ids + [12, 13, 14]
                lab = Lab(zones, 1, ticks=500)
                out = compare(lab, _field(kind, ids), {name: make()}, optimum=False)
        row[name] = out[name].profit
    line = f.ljust(16) + f"{row['v3']:11.0f}"
    for n in ARMS:
        pct = 100 * (row[n] / row["v3"] - 1); tot[n].append(pct)
        line += f"{pct:+10.1f}%"
    print(line, flush=True)
print("mean".ljust(27) + "".join(f"{sum(v) / len(v):+10.1f}%" for v in tot.values()))
print("worst".ljust(27) + "".join(f"{min(v):+10.1f}%" for v in tot.values()))
