# ruff: noqa  (one-off analysis script of the post-mortem; see docs/apex/postmortem.md)
"""What a GPT-6.2 plan computed in each round of the real auction of game 13, as the live bot saw it.

The live bot's stream was down for the first rounds; it saw the auction from round SKIP+1 on. The
rounds before are applied to the world (owners, cash) but are unknown to the agent as closings,
exactly as in runtime/state.py (closed_rounds holds only the rounds whose events were seen).

usage: PYTHONPATH=src:. python auction_account.py EXPORT_DIR SEAT OPPONENT JOURNAL SKIP
"""
from __future__ import annotations

import json
import random
import sys

sys.path.insert(0, "experiments")
import auction_replay as ar  # noqa: E402
from arena.core import base_settings, build_agent, game_params, merged_params  # noqa: E402
from spicebot.api.contract import PHASE_AUCTION  # noqa: E402
from spicebot.core.model import RoundInfo  # noqa: E402
from spicebot.rules.engine import Store, Supplier, World, Zone  # noqa: E402
from spicebot.sim.adapter import observe  # noqa: E402


def main() -> None:
    ex = ar.Export(sys.argv[1])
    seat, name, journal, skip = sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5])
    recs = [json.loads(line) for line in open(journal)]
    seen: dict[int, dict] = {}
    for r in recs:
        if r.get("kind") == "auction":
            d = seen.setdefault(r["round_id"], {"first": r["t"], "opens": []})
            if r["status"] == "OPEN":
                d["opens"].append((r["t"], r["high"], r["leader"]))
            else:
                d["closed"] = r["t"]
        elif r.get("kind") == "bid":
            seen.setdefault(r["round_id"], {"opens": []}).setdefault("bids", []).append(r)
    world = World(game_params(merged_params({})), playing_ticks=500,
                  zones=[Zone(i, n, p, s) for i, n, p, s in ex.zones],
                  stores=[Store(i, n, c, None, 3.0) for i, n, c in ex.stores],
                  suppliers=[Supplier(i, n, p, c) for i, n, p, c in ex.suppliers],
                  balances=dict.fromkeys(ex.teams, ar.RULES.starting_balance))
    agent = build_agent({"kind": "opponent", "name": name}, dict(base_settings().strategy), random.Random("account"))
    zone_names = {sid: tuple(z[1] for z in ex.zones_of[sid]) for sid, _, _ in ex.stores}
    closing: list[int] = []
    closing_prices: dict[int, int] = {}
    auctioned: set[int] = set()
    final_owner = {r["store"]: r["winner"] for r in ex.rounds}
    print(f"{'#':>2} {'store':11s} {'zones':22s} {'cust':>4} {'sold for':>8} {'to':14s} | {'seen high':>9} {'value':>8} {'P75 left':>8} "
          f"{'floor':>5} {'worth':>5} {'cap':>6} {'market':>7} {'n':>2} {'final bid':>9} {'sent':>6} {'real':>6}")
    for n, rnd in enumerate(ex.rounds, 1):
        sid = rnd["store"]
        st = world.stores[sid]
        info_seen = seen.get(rnd["id"], {})
        if n > skip:
            bids = info_seen.get("bids") or []
            if bids:
                high, leader = bids[-1].get("high_bid") or 0, None
            else:
                opens = info_seen.get("opens") or []
                high, leader = (opens[-1][1], opens[-1][2]) if opens else (0, None)
            info = RoundInfo(n, st.name, sid, st.capacity, zone_names[sid], high, leader, 1_800_000_000_000 + n * 10_000)
            obs = observe(world, seat, auction=ar.RULES, phase=PHASE_AUCTION, open_rounds=(info,), rounds_closed=len(auctioned),
                          auctioned_store_ids=auctioned, closing_bids=closing, closing_prices=closing_prices,
                          reveal_game_length=False)
            if n == skip + 1:
                print(f"   [agent sees: team_count {obs.team_count}, playing_ticks {obs.playing_ticks}, max_contract_duration "
                      f"{obs.max_contract_duration}, balance {obs.balance}, reservation {agent.reservation(obs):.1f}, cost guess "
                      f"{agent._cost_guess(obs):.2f}, demand/customer {obs.params.demand_per_customer}]")
            early = agent.auction_bid(obs, info, final=False)
            sent = agent.auction_bid(obs, info, final=True)
            if agent.slots_left(obs) > 0:
                value = agent._value(obs, sid, zone_names[sid], st.capacity)
                best = agent._best_to_come(obs)
                floor = agent._quality_floor(obs)
                worth = agent._worth_it(obs, info)
                cap = agent._limit(obs, info)
                market = agent._market(obs, info, agent.market_quantile)
                fb = agent._final_bid(obs, info, cap)
                extra = (f"{high:9d} {value:8.0f} {best:8.0f} {floor:5.2f} {worth!s:>5} {cap:6d} {market:7.0f} {len(agent._ratios):2d} "
                         f"{fb:9.0f} {sent if sent is not None else '-':>6}")
                if early is not None:
                    extra += f" (early {early})"
            else:
                extra = f"{high:9d} two stores owned: no more bids"
            real = [b.get("amount") for b in bids]
        else:
            extra, real = "not seen: the stream was down", []
        cust = ex.customers(sid, final_owner)
        zones = ", ".join(f"{z[1]} {z[2]}/{len(z[3])}" for z in ex.zones_of[sid])
        print(f"{n:2d} {st.name:11s} {zones:22s} {cust:4.0f} {rnd['price']:8d} {rnd['winner'] or '-':14s} | {extra} {real if real else ''}")
        if rnd["winner"] is not None:
            st.owner = rnd["winner"]
            world.balance[rnd["winner"]] -= rnd["price"]
        if n > skip:
            closing.append(rnd["price"])
            if rnd["winner"] is not None:
                closing_prices[sid] = rnd["price"]
            auctioned.add(sid)


main()
