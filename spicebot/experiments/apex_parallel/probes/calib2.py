"""Calibration of the plan's view of LATER stores: chance to win at each cash level, customers added.
python calib2.py FIELD GAMES [settings-json]"""
import json, sys, random, statistics
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, '.')
from experiments.apex_parallel.lab import jobs_for, setup, customers_at_start, store_customers
from arena.duel import FOCUS
from spicebot.rules.engine import World
from spicebot.sim.auction import run_auction, zone_batches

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
    rival_max = defaultdict(int)
    for b in log:
        if b["team"] != me and b["amount"] <= b["balance"]:
            rival_max[b["store"]] = max(rival_max[b["store"]], b["amount"])
    lots = zone_batches(world, list(world.stores))
    lot_of = {sid: i for i, lot in enumerate(lots) for sid in lot}
    # customers the store would have brought us: zone population over (rival owners + 1)
    def would(sid):
        tot = 0.0
        for z in world.zones:
            if sid in z.store_ids:
                others = sum(1 for t in z.store_ids if t != sid and world.stores[t].owner not in (None, me))
                mine = sum(1 for t in z.store_ids if t != sid and world.stores[t].owner == me)
                tot += z.population / (1 + others + mine) if not mine else 0.0
        return tot
    rows = []
    for t in agent.parallel_trace:
        if "plan" not in t: continue
        sid = t["store"]; ahead = lot_of[sid] - t["plan"]
        for j, chance in t["levels"]:
            bid = max(0.5, j) * t["step"]
            rows.append((ahead, j, chance, 1.0 if rival_max[sid] < bid else 0.0, t["relative"], t["adds"], would(sid)))
    return rows

if __name__ == "__main__":
    field, games = sys.argv[1], int(sys.argv[2])
    setting = json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}
    cell = f"{field}:generated:par"
    focus = {"kind": "spicebot", "strategy": "apex_predator", "set": setting}
    jobs = jobs_for(field, "generated", "ZONE_PARALLEL", games, f"parallel-dev/{cell}/500", focus)
    with ProcessPoolExecutor(max_workers=3) as pool:
        rows = [r for out in pool.map(one, jobs) for r in out]
    m = statistics.fmean
    print(f"{field}: {len(rows)} (later store, cash level) pairs")
    for name, sel_fn in (("relative >= 0.7", lambda r: r[4] >= 0.7), ("relative 0.4-0.7", lambda r: 0.4 <= r[4] < 0.7), ("relative < 0.4", lambda r: r[4] < 0.4)):
        print(f"  {name}")
        for jlo, jhi in ((0, 1), (1, 4), (4, 8), (8, 12), (12, 16), (16, 21)):
            sel = [r for r in rows if sel_fn(r) and jlo <= r[1] < jhi]
            if len(sel) >= 20:
                print(f"    bid {jlo*5}k-{jhi*5}k: n={len(sel):5d} predicted win {m(r[2] for r in sel):.2f} real {m(r[3] for r in sel):.2f}")
        sel = [r for r in rows if sel_fn(r) and r[1] == 0]
        if sel:
            print(f"    customers added: predicted {m(r[5] for r in sel):.0f} real {m(r[6] for r in sel):.0f}")
    for lo, hi in ((1, 3), (3, 7), (7, 30)):
        sel = [r for r in rows if lo <= r[0] < hi]
        if sel: print(f"  lots ahead {lo}-{hi}: predicted win {m(r[2] for r in sel):.2f} real {m(r[3] for r in sel):.2f}")
