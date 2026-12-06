import sys, random
import auction_lab as L
from spicebot.strategy.enhanced_v2 import EnhancedV2Agent
from spicebot.rules.formulas import max_contract_duration
done = []
orig = EnhancedV2Agent._choose_bid
def spy(self, obs, rnd, *, final):
    if getattr(self, "_spy", False) and not done:
        done.append(1)
        v = self._store_value(obs, rnd)
        appeal = self._appeal(obs, rnd.zone_names, rnd.store_id)
        print("store_value", v, "appeal", appeal, "per customer", v / appeal if appeal else None, "wholesale_mean", obs.wholesale_mean, "dpc", obs.params.demand_per_customer, "playing_ticks", obs.playing_ticks, "assumed", self.cfg.assumed_ticks, "k", obs.params.demand_elasticity_k)
        entries = self._entries(obs)
        vals = sorted((round(self._adds(obs, sid, entries)), sid, len(s.zone_ids)) for sid, s in obs.stores.items())
        print("adds:", vals)
        import time
        t = time.perf_counter()
        for _ in range(20):
            entries = self._entries(obs)
        t1 = time.perf_counter()
        for _ in range(20):
            [self._adds(obs, sid, entries) for sid in obs.stores]
        t2 = time.perf_counter()
        print(f"_entries {1000*(t1-t)/20:.2f} ms, all _adds {1000*(t2-t1)/20:.2f} ms")
    return orig(self, obs, rnd, final=final)
EnhancedV2Agent._choose_bid = spy
ob = L.build_agent
def build(spec, strategy, rng):
    a = ob(spec, strategy, rng)
    if spec.get("spy"): a._spy = True
    return a
L.build_agent = build
field, gmap, auc = sys.argv[1].split(":")
L.run({"kind": "spicebot", "strategy": "enhanced_v3", "spy": True}, field, gmap, auc, 1, "auction-dev", workers=1)
