# ruff: noqa  (one-off red-team script; run from spicebot/ with PYTHONPATH=src:.)
"""Replay the auction of one probe game exactly (same seats, map, rng as arena/hostile_probe.py) and
print every round: store, customers, winner, price, and every bid placed, with the focus's cash.

    python experiments/redteam/trace_auction.py <line-up> <map> <seq|par> <ticks> <probe seed> <game index> [focus spec JSON]

The probe seed is the one given to hostile_probe (``redteam-dev2``); the game seed is built the
same way the probe builds it.
"""
import json
import random
import sys
from collections import defaultdict

from arena.core import base_settings, build_agent, game_params, make_map, merged_params
from arena.duel import FIELDS, FOCUS
from arena.fastsim import expand_roster
from spicebot.core.model import AuctionRules
from spicebot.rules.engine import Limits, World
from spicebot.runtime.state import beliefs_from
from spicebot.sim.auction import SEQUENTIAL, ZONE_PARALLEL, run_auction
from spicebot.sim.game import GameConfig

field, map_name, auc, ticks, probe_seed, index = sys.argv[1:7]
focus = json.loads(sys.argv[7]) if len(sys.argv) > 7 else {"kind": "spicebot", "strategy": "enhanced_v3"}
ticks = int(ticks)
seed = f"{probe_seed}/{map_name}/{auc}/{ticks}/g{index}"
settings = base_settings()
p = merged_params({"map": map_name, "playingTicks": ticks, "auctionStrategy": "ZONE_PARALLEL" if auc == "par" else "SEQUENTIAL",
                   "announceLength": False, "auctionRoundDurationSeconds": 2})
seats = expand_roster([{**focus, "label": FOCUS}, *FIELDS[field]])
rng = random.Random(f"{seed}/seats")
order = list(range(len(seats)))
rng.shuffle(order)
game_map = make_map(p, len(seats), seed)
sim = settings.simulation
rules = AuctionRules(int(p["startingBalance"]), int(p["auctionRoundDurationSeconds"]), int(p["auctionPollIntervalMs"]),
                     int(p["auctionBidCooldownMs"]), int(p["auctionMaxStoresPerTeam"]), sim.min_bid, sim.max_bid)
beliefs = beliefs_from(settings.overrides, settings.priors)
strategy = dict(settings.strategy)
log = []  # (round_id, store, team, amount, final, visible high, visible leader, cash)


class Rec:
    def __init__(self, team, agent):
        self.team, self.agent = team, agent
        self.name = getattr(agent, "name", type(agent).__name__)

    def auction_bid(self, obs, rnd, *, final):
        amount = self.agent.auction_bid(obs, rnd, final=final)
        if amount is not None:
            log.append((rnd.round_id, rnd.store_id, self.team, amount, final, rnd.high_bid, rnd.leader, obs.balance))
        return amount

    def actions(self, obs):
        return self.agent.actions(obs)

    def __getattr__(self, k):
        return getattr(self.agent, k)


agents = {}
for idx in order:
    seat = seats[idx]
    agents[seat["team"]] = build_agent(seat["spec"], strategy, random.Random(f"{seed}/agent/{idx}"))
wrapped = {t: Rec(t, a) for t, a in agents.items()}
zones, stores, suppliers = game_map.fresh(float(p.get("initialRating", 3.0)) if "initialRating" in p else 3.0)
params = game_params(p)
world = World(params, playing_ticks=ticks, zones=zones, stores=stores, suppliers=suppliers,
              balances=dict.fromkeys(agents, rules.starting_balance), limits=Limits(sim.max_live_contracts, sim.max_total_contracts))
res = run_auction(world, wrapped, rules, random.Random(f"{seed}/game"),
                  strategy=ZONE_PARALLEL if auc == "par" else SEQUENTIAL, reveal_game_length=False,
                  membership_known=True, beliefs=beliefs)
cust = defaultdict(float)
for z in world.zones:
    open_ = [s for s in z.store_ids if world.stores[s].owner is not None]
    for s in open_:
        cust[s] += z.population / len(open_)
pot = {}
for s in world.stores:
    pot[s] = sum(z.population / len(z.store_ids) for z in world.zones if s in z.store_ids)
zones_of = {s: [z.id for z in world.zones if s in z.store_ids] for s in world.stores}
by_round = defaultdict(list)
for row in log:
    by_round[row[0]].append(row)
cash = {t: rules.starting_balance for t in agents}
short = lambda t: (t or "-")[:14]
for r in res.rounds:
    bs = by_round[r.round_id]
    fb = [f"{'F' if b[4] else 'e'}{b[3]}" for b in bs if b[2] == FOCUS]
    hb = [f"{short(b[2])}:{'F' if b[4] else 'e'}{b[3]}" for b in bs if b[2].startswith("hostile")]
    top = sorted({(b[3], b[2]) for b in bs}, reverse=True)[:4]
    print(f"r{r.round_id:2d} s{r.store_id:2d} z{zones_of[r.store_id]} pot{pot[r.store_id]:5.0f} end{cust[r.store_id]:5.0f} "
          f"-> {short(r.winner):14s} {r.price:6d} {r.outcome[:4]} | focus cash {cash[FOCUS]:6d} own {sum(1 for x in res.rounds[:0])} "
          f"F[{' '.join(fb)}] H[{' '.join(hb)}] top{[(a, short(t)) for a, t in top]}")
    if r.winner:
        cash[r.winner] -= r.price
print("focus stores", [(s.id, zones_of[s.id], round(cust[s.id])) for s in world.stores_of(FOCUS)], "cash", world.balance[FOCUS])
for t in agents:
    if t.startswith("hostile"):
        print(t, "stores", [(s.id, zones_of[s.id], round(cust[s.id])) for s in world.stores_of(t)], "cash", world.balance[t])
print("unsold", [r.store_id for r in res.rounds if r.winner is None])
print("teams with <2 stores", {t: len(world.stores_of(t)) for t in agents if len(world.stores_of(t)) < 2})
