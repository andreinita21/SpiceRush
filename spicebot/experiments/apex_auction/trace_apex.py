"""One simulated auction with the focus (apex_predator) traced: a line per final call."""
import sys, json
import auction_lab as L
from spicebot.strategy.apex.auction import AuctionMixin

orig = AuctionMixin._choose_bid
def spy(self, obs, rnd, *, final):
    out = orig(self, obs, rnd, final=final)
    if getattr(self, "_spy", False) and final:
        op = self._auction_open.get(rnd.store_id)
        val = op.values.get(rnd.store_id, 0) if op else 0
        plan = self._auction_plan
        risk = self._first_store_at_risk(obs)
        extra = ""
        if plan is not None and plan.key[1] == rnd.store_id:
            free = plan.key[3]
            cur = [(b, round(c, 2)) for b, c in plan.curve]
            pick = cur[:: max(1, len(cur) // 6)]
            extra = f" wait {plan.table[free][-1]/1000:.0f}k win0 {plan.table[free-1][-1]/1000:.0f}k gain/c {plan.gain:.0f} curve {pick}"
        ev = self.rivals.evidence(obs.rounds_closed, val, self.cfg.auction_alike_span, self.cfg.auction_memory) if val > 0 else 0
        print(f"r{obs.rounds_closed+1:2d} s{rnd.store_id:<3d} v{val:4.0f} own{len(obs.my_store_ids)} cash {obs.balance:6d} seen {rnd.high_bid:6d} risk {int(risk)} ev {ev:4.1f} -> {out}{extra}"[:330])
    return out
AuctionMixin._choose_bid = spy
ob = L.build_agent
def build(spec, strategy, rng):
    a = ob(spec, strategy, rng)
    if spec.get("spy"): a._spy = True
    return a
L.build_agent = build
cell, idx = sys.argv[1], int(sys.argv[2])
sets = json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}
field, gmap, auc = cell.split(":")
spec = {"kind": "spicebot", "strategy": "apex_predator", "spy": True}
if sets: spec["set"] = sets
g = L.run(spec, field, gmap, auc, 1, "auction-dev", workers=1, first=idx)[0]
f = g["focus"]
prices = {r["store"]: (r["price"], r["winner"]) for r in g["rounds"]}
print("stores", g["stores"][f], "paid", g["paid"][f], "cust", round(g["customers"][f]), "errors", g["errors"].get(f), "ms", [round(x, 1) for x in g["ms"][f]])
print("prices:", " ".join(f"{r['store']}:{r['price']}" for r in g["rounds"]))
