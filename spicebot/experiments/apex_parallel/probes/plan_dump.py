"""Dump what the plan believes at the first lot of one auction."""
import json, sys, random
sys.path.insert(0, '.')
from experiments.apex_parallel.lab import jobs_for, setup
from arena.duel import FOCUS
from spicebot.rules.engine import World
from spicebot.sim.auction import run_auction, zone_batches
field, index = sys.argv[1], int(sys.argv[2])
cell = f"{field}:generated:par"
focus = {"kind": "spicebot", "strategy": "apex_predator", "set": {}}
job = jobs_for(field, "generated", "ZONE_PARALLEL", index + 1, f"parallel-dev/{cell}/500", focus)[index]
seats = [dict(s) for s in job["seats"]]
for s in seats:
    if s["entry"] == FOCUS: s["spec"] = focus
game_map, agents, config, team_of, log = setup({**job, "seats": seats})
me = next(t for t, s in team_of.items() if s["entry"] == FOCUS)
agent = agents[me]._agent
agent.parallel_trace = []
zones, stores, suppliers = game_map.fresh(config.params.initial_rating)
world = World(config.params, playing_ticks=config.playing_ticks, zones=zones, stores=stores, suppliers=suppliers,
              balances=dict.fromkeys(agents, config.rules.starting_balance), limits=config.limits)
result = run_auction(world, agents, config.rules, random.Random(f"{job['seed']}/game"), strategy=config.auction_strategy,
                     reveal_game_length=config.reveal_game_length, membership_known=config.membership_known)
lots = zone_batches(world, list(world.stores))
lot_of = {sid: i for i, lot in enumerate(lots) for sid in lot}
first = [t for t in agent.parallel_trace if t.get("plan") == 0]
value = next(t for t in agent.parallel_trace if "value" in t)["value"]
print("value per customer", value)
for t in sorted(first, key=lambda t: (lot_of[t["store"]], -t["adds"])):
    print(f"lot {lot_of[t['store']]:2d} store {t['store']:3d} rel={t['relative']:.2f} adds={t['adds']:.0f} levels={[(j, round(c, 2)) for j, c in t['levels']]}")
dec = next(t for t in agent.parallel_trace if "later" in t)
print("later[2] (cash 0..100k):", [round(x / 1e6, 2) for x in dec["later"][2]])
print("later[1]:", [round(x / 1e6, 2) for x in dec["later"][1]])
print("later[0]:", [round(x / 1e6, 2) for x in dec["later"][0]])
