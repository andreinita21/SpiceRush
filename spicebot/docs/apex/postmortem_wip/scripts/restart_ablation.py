"""At the restart tick: give a fresh object one piece of the continuing object's memory at a time."""
import copy
import sys
import arena.apex_restart as ar
from spicebot.core.model import CancelContract, SubmitContract

GROUPS = {
    "nothing": [],
    "_demand": ["_demand"],
    "_memo": ["_memo"],
    "_rival_price": ["_rival_price"],
    "demand+memo+rival": ["_demand", "_memo", "_rival_price"],
    "supply (_supply_*, _queue_lost)": None,  # filled below
    "all differing": "ALL",
}
summary = {}

def attrs(agent):
    out = {}
    for cls in type(agent).__mro__:
        for name in getattr(cls, "__slots__", ()):
            if hasattr(agent, name):
                out[name] = getattr(agent, name)
    out.update(getattr(agent, "__dict__", {}))
    return out

orig_actions = ar._Restarted.actions

def actions(self, obs):
    if self._done or obs.tick < self._at:
        return self._inner.actions(obs)
    kept_attrs = attrs(self._inner)
    probe = ar._build(self._spec, *self._args)
    fresh_attrs = attrs(probe)
    differing = [k for k in kept_attrs if k in fresh_attrs and repr(kept_attrs[k])[:2000] != repr(fresh_attrs[k])[:2000]]
    supply = [k for k in differing if k.startswith("_supply") or k == "_queue_lost"]
    line = []
    for name, keys in GROUPS.items():
        keys = supply if keys is None else (differing if keys == "ALL" else keys)
        fresh = ar._build(self._spec, *self._args)
        for k in keys:
            setattr(fresh, k, copy.deepcopy(kept_attrs[k]))
        acts, origin = ar._traced_decision(fresh, obs)
        nc = sum(isinstance(a, CancelContract) for a in acts)
        no = sum(isinstance(a, SubmitContract) for a in acts)
        line.append(f"{name}: {nc} cancels {no} orders")
        summary.setdefault(name, [0, 0])
        summary[name][0] += nc
        summary[name][1] += no
    print(f"{self._label} tick {obs.tick}: " + " | ".join(line), flush=True)
    return orig_actions(self, obs)

ar._Restarted.actions = actions
spec, cells, games = sys.argv[1], sys.argv[2], sys.argv[3]
sys.argv = ["x", "--spec", spec, "--cells", cells, "--games", games, "--at", "100", "--seed", "postmortem-restart"]
ar.main()
print("TOTAL cancels/orders by memory given back:", summary)
