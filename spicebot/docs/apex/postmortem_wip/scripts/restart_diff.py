"""At the restart tick, which attributes of the continuing object differ from a fresh one's."""
import sys
import arena.apex_restart as ar

orig = ar._traced_decision
seen = {"n": 0}

def attrs(agent):
    out = {}
    for cls in type(agent).__mro__:
        for name in getattr(cls, "__slots__", ()):
            if hasattr(agent, name):
                out[name] = getattr(agent, name)
    out.update(getattr(agent, "__dict__", {}))
    return out

def traced(agent, obs):
    seen["n"] += 1
    if seen["n"] % 2 == 1:
        traced.kept = attrs(agent)
    else:
        fresh = attrs(agent)
        kept = traced.kept
        print(f"--- tick {obs.tick}: attributes that differ (kept -> fresh), before deciding")
        for k in sorted(set(kept) | set(fresh)):
            a, b = kept.get(k), fresh.get(k)
            try:
                same = a == b
            except Exception:
                same = repr(a) == repr(b)
            if not same:
                print(f"  {k}: {repr(a)[:110]}  ->  {repr(b)[:70]}")
    return orig(agent, obs)

ar._traced_decision = traced
sys.argv = ["x", "--spec", '{"kind":"spicebot","strategy":"apex_predator"}', "--cells", "arena20:sunday40:seq",
            "--games", "1", "--at", "100", "--seed", "postmortem-restart-try"]
ar.main()
