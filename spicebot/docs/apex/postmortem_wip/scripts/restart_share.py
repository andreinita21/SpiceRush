"""Causality check: the fresh object with initial_supply_share = 1 (the 0.6 warm-up rule neutral)."""
import sys
from dataclasses import replace
import arena.apex_restart as ar

orig_build = ar._build
def build(spec, *rest):
    agent = orig_build(spec, *rest)
    if getattr(build, "armed", False):
        agent.cfg = replace(agent.cfg, initial_supply_share=1.0)
    return agent

orig_actions = ar._Restarted.actions
def actions(self, obs):
    if not self._done and obs.tick >= self._at:
        build.armed = True
        try:
            return orig_actions(self, obs)
        finally:
            build.armed = False
    return orig_actions(self, obs)

ar._build = build
ar._Restarted.actions = actions
sys.argv = ["x", "--spec", '{"kind":"spicebot","strategy":"apex_predator"}', "--cells", sys.argv[1], "--games", sys.argv[2],
            "--at", "100", "--seed", "postmortem-restart"]
ar.main()
