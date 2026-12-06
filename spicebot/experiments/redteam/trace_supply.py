# ruff: noqa  (one-off red-team script; run from spicebot/ with PYTHONPATH=src:.)
"""Trace one game: visible room at the cheapest suppliers, the focus's orders and cancellations there."""
import random, sys, json
from arena.core import base_settings, build_agent, game_params, make_map, merged_params
from arena.duel import FIELDS, FOCUS
from arena.fastsim import expand_roster
from spicebot.core.model import AuctionRules, CancelContract, SubmitContract, SetPrice
from spicebot.rules.engine import Limits, World, QUEUED, ACTIVE
from spicebot.runtime.state import beliefs_from
from spicebot.sim.adapter import observe, shared_view, apply
from spicebot.sim.auction import SEQUENTIAL, ZONE_PARALLEL, run_auction

field, game_map_name, auction, ticks, seed = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5]
watch = sys.argv[6].split(",") if len(sys.argv) > 6 else [FOCUS]
t0, t1 = (int(sys.argv[7]), int(sys.argv[8])) if len(sys.argv) > 8 else (0, 60)
settings = base_settings()
p = merged_params({"map": game_map_name, "playingTicks": ticks, "auctionStrategy": "ZONE_PARALLEL" if auction == "par" else "SEQUENTIAL",
                   "announceLength": False, "auctionRoundDurationSeconds": 2})
seats = expand_roster([{"kind": "spicebot", "strategy": "enhanced_v3", "label": FOCUS}, *FIELDS[field]])
rng = random.Random(f"{seed}/seats"); order = list(range(len(seats))); rng.shuffle(order)
gm = make_map(p, len(seats), seed)
sim = settings.simulation
rules = AuctionRules(int(p["startingBalance"]), 2, 250, 500, 2, sim.min_bid, sim.max_bid)
strategy = dict(settings.strategy)
agents = {}
for idx in order:
    seat = seats[idx]
    agents[seat["team"]] = build_agent(seat["spec"], strategy, random.Random(f"{seed}/agent/{idx}"))
zones, stores, suppliers = gm.fresh(3.0)
params = game_params(p)
world = World(params, playing_ticks=ticks, zones=zones, stores=stores, suppliers=suppliers,
              balances=dict.fromkeys(agents, rules.starting_balance), limits=Limits(256, 5000))
g = random.Random(f"{seed}/game")
auc = run_auction(world, agents, rules, g, strategy=ZONE_PARALLEL if auction == "par" else SEQUENTIAL, reveal_game_length=False, membership_known=True)
beliefs = beliefs_from(settings.overrides, settings.priors)
cheap = sorted(world.suppliers.values(), key=lambda s: (s.price, s.id))[:2]
cheap_ids = [s.id for s in cheap]
print("cheap suppliers", [(s.id, s.price, s.capacity) for s in cheap])
for w in watch:
    print(w, "stores", [(s.id, s.capacity) for s in world.stores_of(w)], "cash", world.balance[w])
teams = list(agents)
while not world.finished:
    view = shared_view(world, {})
    g.shuffle(teams)
    line = f"t{world.tick:3d} free " + " ".join(f"{world.suppliers[i].free:5d}" for i in cheap_ids)
    notes = []
    for team in teams:
        obs = observe(world, team, auction=rules, beliefs=beliefs, reveal_game_length=False, classifications={}, shared=view,
                      closing_bids=auc.closing_bids, closing_prices=auc.closing_prices)
        try:
            acts = list(agents[team].actions(obs))
        except Exception as e:
            acts = []; notes.append(f"{team} ERROR {e!r}")
        if team in watch:
            for a in acts:
                if isinstance(a, SubmitContract):
                    notes.append(f"{team[:8]} +S{a.supplier_id} q{a.qty} @{a.price} d{a.duration}")
                elif isinstance(a, CancelContract):
                    c = world.contracts.get(a.contract_id)
                    if c: notes.append(f"{team[:8]} -c{c.id} S{c.supplier_id} q{c.qty} {c.status[:1]} d{c.duration}")
        rej = apply(world, team, acts)
        if rej and team in watch:
            notes.append(f"{team[:8]} REJECTED {[str(r[1]) for r in rej]}")
    if t0 <= world.tick <= t1:
        bal = " ".join(f"{w[:8]}:{world.balance[w]}" for w in watch)
        print(line, "|", bal, "|", "; ".join(notes))
    world.step()
for w in watch:
    print(w, "score", world.score(w))
