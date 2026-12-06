import json, sys, random
sys.path.insert(0, '.')
from experiments.apex_parallel.lab import jobs_for, setup
from arena.duel import FOCUS
from spicebot.rules.engine import World
from spicebot.sim.auction import run_auction
field, index, stop = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
cell = f"{field}:generated:par"
focus = {"kind": "spicebot", "strategy": "apex_predator", "set": {}}
job = jobs_for(field, "generated", "ZONE_PARALLEL", index + 1, f"parallel-dev/{cell}/500", focus)[index]
seats = [dict(s) for s in job["seats"]]
for s in seats:
    if s["entry"] == FOCUS: s["spec"] = focus
game_map, agents, config, team_of, log = setup({**job, "seats": seats})
me = next(t for t, s in team_of.items() if s["entry"] == FOCUS)
agent = agents[me]._agent
orig = agent._par_sealed
def spy(obs, outlook):
    if outlook.lot == stop:
        for s in agent.parallel_sales: print(f"  sale lot={s.lot} rel={s.relative:.2f} visible={s.visible:.3f} ours={s.ours} sealed={s.sealed:.3f} rival={s.rival}")
        for r in obs.open_rounds:
            led = r.leader is not None and r.high_bid >= agent.cfg.parallel_serious * outlook.unit[r.store_id]
            pairs = agent._par_comparable(outlook.relative[r.store_id], led, r.high_bid / outlook.unit[r.store_id] if led else 0.0)
            print("store", r.store_id, "rel", round(outlook.relative[r.store_id], 2), "led", led, [(round(p, 3), round(w, 2)) for p, w in pairs])
    return orig(obs, outlook)
agent._par_sealed = spy
zones, stores, suppliers = game_map.fresh(config.params.initial_rating)
world = World(config.params, playing_ticks=config.playing_ticks, zones=zones, stores=stores, suppliers=suppliers,
              balances=dict.fromkeys(agents, config.rules.starting_balance), limits=config.limits)
run_auction(world, agents, config.rules, random.Random(f"{job['seed']}/game"), strategy=config.auction_strategy,
            reveal_game_length=config.reveal_game_length, membership_known=config.membership_known)
