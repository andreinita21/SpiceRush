# ruff: noqa  (one-off analysis script of the pricing agent; see docs/apex/pricing.md, STATUS AT PAUSE)
"""Lab table: profit of each arm against enhanced_v3 in the same seat, per field (percent)."""
import contextlib, io, json, sys
from arena.apex_pricing_lab import Lab, Policy, AgentPolicy, Script, V3, _field, compare, real_zone

def spec(**s):
    return {"kind": "spicebot", "strategy": "apex_predator", "modules": ["pricing"], "set": s}

ARMS = json.loads(sys.argv[1]) if len(sys.argv) > 1 else {
    "exact": dict(pricing_exact_reading=True),
    "plan": dict(pricing_plan=True),
    "plan+exact": dict(pricing_plan=True, pricing_exact_reading=True),
}
FIELDS = sys.argv[2].split(",") if len(sys.argv) > 2 else ["fixed33", "leader31", "collapse", "followers", "mixed", "attack28", "fixed38", "myopic", "v3", "self", "real:zone10", "real:zone3_7", "fixed33:150", "followers:150", "fixed33:two", "followers:two", "mixed:two"]
print("field".ljust(16) + "v3 profit".rjust(11) + "".join(n.rjust(14) for n in ARMS))
tot = {n: 0.0 for n in ARMS}
for f in FIELDS:
    row = {}
    for name, s in [("v3", None)] + list(ARMS.items()):
        arm = V3 if s is None else spec(**s)
        with contextlib.redirect_stdout(io.StringIO()):
            if f.startswith("real:"):
                lab, rivals, ratings, own = real_zone(f[5:])
                out = compare(lab, lambda rivals=rivals: rivals, {name: arm}, optimum=False, exogenous=ratings)
            else:
                kind, _, opt = f.partition(":")
                ticks = int(opt) if opt.isdigit() else 500
                ids = [2, 3, 4]
                zones = {1: (470, (1, *ids))}
                if opt == "two":
                    others = [12, 13, 14]
                    zones[2] = (470, (1, *others)); ids = ids + others
                lab = Lab(zones, 1, ticks=ticks)
                if kind == "self":
                    me = arm
                    field = (lambda ids=ids, me=me: {i: AgentPolicy(me, seed=i) for i in ids})
                else:
                    field = _field(kind, ids)
                out = compare(lab, field, {name: arm}, optimum=False)
        row[name] = out[name].profit
    line = f.ljust(16) + f"{row['v3']:11.0f}"
    for n in ARMS:
        if f.startswith("self"):
            line += f"{row[n]:14.0f}"
        else:
            pct = 100 * (row[n] / row["v3"] - 1); tot[n] += pct
            line += f"{pct:+13.1f}%"
    print(line, flush=True)
print("sum of %".ljust(27) + "".join(f"{tot[n]:+13.1f}%" for n in ARMS))
