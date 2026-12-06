"""At the restart: what the old object's supply module knew about the suppliers, next to the
cancellations the fresh one makes in the next 10 ticks for queue patience.

    PYTHONPATH=src:. python docs/apex/postmortem_wip/scripts/restart_supply.py arena20:sunday40:seq,arena20:generated:par 4
"""
import sys

import arena.apex_restart as ar

KNOWN = {}
orig_actions = ar._Restarted.actions


def actions(self, obs):
    if not self._done and obs.tick >= self._at:
        k = getattr(self._inner, "_supply_known", None)
        queued = {c.id: (c.supplier_id, obs.tick - (c.end_tick - c.duration)) for c in obs.contracts if not c.active}
        KNOWN[self._label] = {
            "premium": dict(getattr(k, "premium", {}) or {}),
            "full_since": dict(getattr(k, "full_since", {}) or {}),
            "lost": dict(getattr(k, "lost", {}) or {}),
            "queue_lost": dict(getattr(self._inner, "_queue_lost", {}) or {}),
            "queued_since_old": {cid: t for cid, t in (getattr(self._inner, "_queued_since", {}) or {}).items()},
            "standing": sorted(getattr(self._inner, "_supply_standing", ()) or ()),
            "waiting": sorted(getattr(self._inner, "_supply_waiting", ()) or ()),
            "queued_found": queued,
        }
    return orig_actions(self, obs)


ar._Restarted.actions = actions
sys.argv = ["x", "--spec", '{"kind":"spicebot","strategy":"apex_predator"}', "--cells", sys.argv[1], "--games", sys.argv[2],
            "--at", "100", "--seed", "postmortem-restart"]
ar.main()
print("\n=== supply knowledge of the old object at the restart, and patience cancels of the fresh one after it")
for game, k in KNOWN.items():
    after = [c for c in ar._AROUND if c["game"] == game and c["dt"] > 0 and c["rule"].endswith(":249")]
    print(game, "premium", k["premium"], "full_since", k["full_since"], "lost", k["lost"], "queue_lost", k["queue_lost"])
    print("    queued contracts found (id: supplier, age):", k["queued_found"], "| old object's queue clocks:", k["queued_since_old"])
    print("    old object's standing requests:", k["standing"], "waiting on purpose:", k["waiting"])
    for c in after:
        print("    patience cancel", {x: c[x] for x in ("dt", "id", "supplier", "age", "price", "qty", "duration", "cost")})
