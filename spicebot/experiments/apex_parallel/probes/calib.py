"""Calibration of the planner: predicted win chance / customers / plan worth against what happened.
python calib.py FIELD GAMES [settings-json] [map]"""
import json, sys, random, statistics
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, '.')
from experiments.apex_parallel.lab import jobs_for, setup, customers_at_start, store_customers
from arena.duel import FOCUS
from spicebot.rules.engine import World
from spicebot.sim.auction import run_auction

def one(job):
    seats = [dict(s) for s in job["seats"]]
    for s in seats:
        if s["entry"] == FOCUS: s["spec"] = job["focus"]
    game_map, agents, config, team_of, log = setup({**job, "seats": seats})
    me = next(t for t, s in team_of.items() if s["entry"] == FOCUS)
    agent = agents[me]._agent
    agent.parallel_trace = []
    zones, stores, suppliers = game_map.fresh(config.params.initial_rating)
    world = World(config.params, playing_ticks=config.playing_ticks, zones=zones, stores=stores, suppliers=suppliers,
                  balances=dict.fromkeys(agents, config.rules.starting_balance), limits=config.limits)
    result = run_auction(world, agents, config.rules, random.Random(f"{job['seed']}/game"), strategy=config.auction_strategy,
                         reveal_game_length=config.reveal_game_length, membership_known=config.membership_known)
    rounds = {r.store_id: r for r in result.rounds}
    per_store = store_customers(world)
    cust = customers_at_start(world).get(me, 0.0)
    out = {"customers": cust, "paid": result.paid[me], "bids": [], "first": None, "unsold": []}
    for t in [x for x in agent.parallel_trace if "later" in x]:
        if out["first"] is None:
            out["first"] = (t["stay"], t["value"])
        for s in t["stores"]:
            r = rounds[s["store"]]
            if s["high"] == 0:
                out["unsold"].append((s["unsold"], 1.0 if r.high_bid == 0 else 0.0, s["relative"])) if not (t["picked"] and t["picked"][0] == s["store"]) else None
        if t["picked"]:
            sid, bid, wins, gain = t["picked"]
            r = rounds[sid]
            out["bids"].append((wins, 1.0 if r.winner == me else 0.0, gain / t["value"], per_store.get(sid, 0.0) if r.winner == me else None, bid, t["lot"]))
    return out

if __name__ == "__main__":
    field, games = sys.argv[1], int(sys.argv[2])
    setting = json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}
    gmap = sys.argv[4] if len(sys.argv) > 4 else 'generated'
    cell = f"{field}:{gmap}:par"
    focus = {"kind": "spicebot", "strategy": "apex_predator", "set": setting}
    jobs = jobs_for(field, gmap, "ZONE_PARALLEL", games, f"parallel-dev/{cell}/500", focus)
    with ProcessPoolExecutor(max_workers=3) as pool:
        outs = list(pool.map(one, jobs))
    m = statistics.fmean
    print(f"{field}: customers {m(o['customers'] for o in outs):.0f} paid {m(o['paid'] for o in outs):.0f}")
    firsts = [o for o in outs if o["first"]]
    pred = m(o["first"][0] for o in firsts)
    real = m(o["customers"] * o["first"][1] + 100000 - o["paid"] for o in firsts)
    print(f"  plan worth at the first lot: predicted {pred:.0f}, realised {real:.0f} (ratio {pred / real:.2f})")
    bids = [b for o in outs for b in o["bids"]]
    for lo, hi in ((0, .2), (.2, .4), (.4, .6), (.6, .8), (.8, 1.01)):
        sel = [b for b in bids if lo <= b[0] < hi]
        if sel:
            print(f"  sealed bids with predicted win chance {lo:.1f}-{hi:.1f}: n={len(sel)} predicted {m(b[0] for b in sel):.2f} won {m(b[1] for b in sel):.2f}")
    won = [b for b in bids if b[3] is not None]
    if won:
        print(f"  stores won: predicted to add {m(b[2] for b in won):.0f} customers, brought {m(b[3] for b in won):.0f}; mean price {m(b[4] for b in won):.0f}")
    uns = [u for o in outs for u in o["unsold"]]
    for lo, hi in ((0, .2), (.2, .4), (.4, .6), (.6, .8), (.8, 1.01)):
        sel = [u for u in uns if lo <= u[0] < hi]
        if sel:
            print(f"  unled stores with predicted chance of no rival bid {lo:.1f}-{hi:.1f}: n={len(sel)} predicted {m(u[0] for u in sel):.2f} happened {m(u[1] for u in sel):.2f}")
