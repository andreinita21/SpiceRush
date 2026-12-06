"""Lab only: the explicit portfolio rule the leaders of the real matches played, as a benchmark.

One of the best stores at up to ``top`` of the starting budget, then (or before) a decent store
in a quiet round for what is left above a reserve. Everything else, and a first store at risk,
is the decision of enhanced_v3. Built from a spec with a "portfolio" key (see ``wrap``)."""
from __future__ import annotations

from spicebot.strategy.apex_predator import ApexPredatorAgent

DEFAULT = {"top": 0.90, "alike": 0.85, "reserve": 8000, "decent": 0.25, "small": 0.04}


class PortfolioAgent(ApexPredatorAgent):
    pf = DEFAULT

    def _choose_bid(self, obs, rnd, *, final):  # type: ignore[no-untyped-def]
        usual = super()._choose_bid(obs, rnd, final=final)
        rules, sid = obs.auction, rnd.store_id
        if rules is None or sid is None or len(obs.open_rounds) != 1 or sid not in obs.stores or not self._map_known(obs):
            return usual
        owned = len(obs.my_store_ids)
        if owned >= rules.max_stores_per_team:
            return None
        if owned == 0 and self._first_store_at_risk(obs):
            return usual
        if not final:
            return None
        pf = self.pf
        per_zone = {z.id: z.population / max(1, len(z.store_ids)) for z in obs.zones.values()}
        quality = {s: sum(per_zone.get(z, 0.0) for z in st.zone_ids) for s, st in obs.stores.items()}
        best = max(quality.values())
        is_top = lambda s: quality[s] >= pf["alike"] * best  # noqa: E731
        unsold = [s for s, st in obs.stores.items() if st.owner is None and s not in obs.auctioned_store_ids and s != sid]
        have_top = any(is_top(s) for s in obs.my_store_ids)
        tops_left = sum(1 for s in unsold if is_top(s))
        seen = rnd.high_bid if rnd.leader not in (None, obs.me) else 0
        start = rules.starting_balance
        cash = obs.balance
        if not have_top:
            if is_top(sid):
                bid = min(int(pf["top"] * start), cash - pf["reserve"])
                return bid if bid > seen and bid >= rules.min_bid else None
            if tops_left == 0:
                return usual
            if owned == 0 and quality[sid] >= pf["decent"] * best:
                bid = min(int(pf["small"] * start), cash - pf["reserve"] - int(pf["top"] * start))
                return bid if bid > seen and bid >= rules.min_bid else None
            return None
        if quality[sid] >= pf["decent"] * best:
            bid = cash - pf["reserve"]
            return bid if bid > seen and bid >= rules.min_bid else None
        return None


def wrap(build):
    def build_agent(spec, strategy, rng):
        if not spec.get("portfolio"):
            return build(spec, strategy, rng)
        inner = {k: v for k, v in spec.items() if k != "portfolio"}
        inner["set"] = {**inner.get("set", {}), "auction_lookahead": False}
        agent = build(inner, strategy, rng)
        agent.__class__ = PortfolioAgent
        agent.pf = {**DEFAULT, **(spec["portfolio"] if isinstance(spec["portfolio"], dict) else {})}
        return agent
    return build_agent
