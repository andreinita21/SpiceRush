import sys, json
import auction_lab as L
from spicebot.strategy.enhanced_v2 import EnhancedV2Agent
from spicebot.strategy.adaptive import AdaptiveAgent

seen = {}
orig = EnhancedV2Agent._choose_bid
def spy(self, obs, rnd, *, final):
    out = orig(self, obs, rnd, final=final)
    if getattr(self, "_spy", False) and final:
        to_come = len(obs.stores) - obs.rounds_closed - len(obs.open_rounds)
        print(f"  r{obs.rounds_closed+1:2d} s{rnd.store_id:<3d} owned {len(obs.my_store_ids)} cash {obs.balance:6d} high {rnd.high_bid:6d} at_risk {self._first_store_at_risk(obs)!s:5} to_come {to_come} rival_slots {self._rival_open_slots(obs)} cover {self._cover(obs):.2f} -> {out}")
    return out
EnhancedV2Agent._choose_bid = spy
orig_build = L.build_agent
def build(spec, strategy, rng):
    a = orig_build(spec, strategy, rng)
    if spec.get("spy"):
        a._spy = True
    return a
L.build_agent = build
cell, idx = sys.argv[1], int(sys.argv[2])
field, gmap, auc = cell.split(":")
res = L.run({"kind": "spicebot", "strategy": "enhanced_v3", "spy": True}, field, gmap, auc, 1, "auction-dev", workers=1, first=idx)
g = res[0]
print("stores", g["stores"][g["focus"]], "paid", g["paid"][g["focus"]], "cust", round(g["customers"][g["focus"]]))
