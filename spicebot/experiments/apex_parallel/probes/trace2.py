"""Trace the planner's sealed decisions in one auction: python trace2.py FIELD INDEX [settings-json]"""
import json, sys, random
sys.path.insert(0, '.')
from experiments.apex_parallel.lab import jobs_for, setup, customers_at_start, store_customers
from arena.duel import FOCUS
from spicebot.rules.engine import World
from spicebot.sim.auction import run_auction, zone_batches
field, index = sys.argv[1], int(sys.argv[2])
setting = json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}
gmap = sys.argv[4] if len(sys.argv) > 4 else 'generated'
cell = f"{field}:{gmap}:par"
focus = {"kind": "spicebot", "strategy": "apex_predator", "set": setting}
job = jobs_for(field, gmap, "ZONE_PARALLEL", index + 1, f"parallel-dev/{cell}/500", focus)[index]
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
rounds = {r.store_id: r for r in result.rounds}
per_store = store_customers(world)
zones_of = {s: [z.id for z in world.zones if s in z.store_ids] for s in world.stores}
pop = {z.id: z.population for z in world.zones}
print(f"me={me} lots={len(lots)} final: stores={[s.id for s in world.stores_of(me)]} paid={result.paid[me]} customers={customers_at_start(world).get(me, 0):.0f}")
for t in [x for x in agent.parallel_trace if "later" in x]:
    print(f"--- lot {t['lot']} free={t['free']} cash={t['balance']} sales={t['sales']} stay={t['stay']:.0f} later1@cash={t['later'][t['free']-1][-1]:.0f} later1@0={t['later'][t['free']-1][0]:.0f} choice={t['choice']}")
    for s in t['stores']:
        r = rounds[s['store']]
        bids = ' '.join(f"{b}:{w:.2f}:{e/1000:.0f}k" for b, w, e in s['bids'][:9])
        print(f"   store {s['store']:3d} zones={zones_of[s['store']]} pops={[pop[z] for z in zones_of[s['store']]]} rel={s['relative']:.2f} unit={s['unit']:.0f} adds={s['adds']:.0f} unsold={s['unsold']:.2f} seen_high={s['high']} | closed high={r.high_bid} winner={r.winner} ({r.outcome}) cust={per_store.get(s['store'], 0):.0f} | {bids}")
