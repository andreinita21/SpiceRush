"""Auction-only laboratory: the auction of a duel game, with every bid attempt logged.

Replicates arena.fastsim.play_one up to the end of the auction (same seeds, so the auction is
the one of the corresponding duel game), wraps every agent to record its attempts.
"""
from __future__ import annotations

import json
import random
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from typing import Any

from arena.core import base_settings, build_agent, game_params, make_map, merged_params
from arena.duel import FIELDS, FOCUS
from arena.fastsim import expand_roster
from spicebot.core.model import AuctionRules
from spicebot.rules.engine import Limits, World
from spicebot.runtime.state import beliefs_from
from spicebot.sim.auction import SEQUENTIAL, ZONE_PARALLEL, run_auction

AUCTIONS = {"seq": "SEQUENTIAL", "par": "ZONE_PARALLEL"}


class Recorder:
    def __init__(self, inner: Any, team: str, log: list) -> None:
        self.inner, self.team, self.log = inner, team, log
        self.name = getattr(inner, "name", type(inner).__name__)
        self.ms = 0.0
        self.calls = 0
        self.ms_max = 0.0

    def auction_bid(self, obs, rnd, *, final):
        t0 = time.perf_counter()
        try:
            amount = self.inner.auction_bid(obs, rnd, final=final)
        finally:
            dt = (time.perf_counter() - t0) * 1000
            self.ms += dt
            self.calls += 1
            self.ms_max = max(self.ms_max, dt)
        if amount is not None:
            self.log.append((rnd.store_id, self.team, int(amount), bool(final), obs.balance, len(obs.my_store_ids),
                             rnd.high_bid))
        return amount

    def actions(self, obs):
        return self.inner.actions(obs)


def auction_only(job: dict[str, Any]) -> dict[str, Any]:
    settings = base_settings()
    p = merged_params(job["params"])
    seats = job["seats"]
    seed = job["seed"]
    rng = random.Random(f"{seed}/seats")
    order = list(range(len(seats)))
    rng.shuffle(order)
    game_map = make_map(p, len(seats), job.get("map_seed", seed))
    truth = game_params(p)
    sim = settings.simulation
    rules = AuctionRules(int(p["startingBalance"]), int(p["auctionRoundDurationSeconds"]),
                         int(p["auctionPollIntervalMs"]), int(p["auctionBidCooldownMs"]),
                         int(p["auctionMaxStoresPerTeam"]), sim.min_bid, sim.max_bid)
    strategy = dict(settings.strategy)
    log: list = []
    agents = {}
    entry_of = {}
    for idx in order:
        seat = seats[idx]
        spec = job["focus"] if seat["entry"] == FOCUS else seat["spec"]
        agents[seat["team"]] = Recorder(build_agent(spec, strategy, random.Random(f"{seed}/agent/{idx}")), seat["team"], log)
        entry_of[seat["team"]] = seat["entry"]
    zones, stores, suppliers = game_map.fresh(truth.initial_rating)
    world = World(truth, playing_ticks=int(p["playingTicks"]), zones=zones, stores=stores, suppliers=suppliers,
                  balances=dict.fromkeys(agents, rules.starting_balance),
                  limits=Limits(sim.max_live_contracts, sim.max_total_contracts))
    res = run_auction(world, agents, rules, random.Random(f"{seed}/game"),
                      strategy=ZONE_PARALLEL if p["auctionStrategy"] == "ZONE_PARALLEL" else SEQUENTIAL,
                      reveal_game_length=bool(p["announceLength"]), membership_known=True)
    zone_of = {s: [z.id for z in world.zones if s in z.store_ids] for s in world.stores}
    pop = {z.id: z.population for z in world.zones}
    zstores = {z.id: list(z.store_ids) for z in world.zones}
    owner = {sid: s.owner for sid, s in world.stores.items()}
    cust = dict.fromkeys(agents, 0.0)
    for z in world.zones:
        open_ = [s for s in z.store_ids if owner[s] is not None]
        for s in open_:
            cust[owner[s]] += z.population / len(open_)
    by_store: dict[int, list] = {}
    for sid, team, amount, final, bal, owned, high in log:
        by_store.setdefault(sid, []).append((team, amount, final, bal, owned, high))
    rounds = []
    for r in res.rounds:
        rounds.append({"store": r.store_id, "zones": zone_of[r.store_id], "high": r.high_bid, "leader": r.leader,
                       "winner": r.winner, "price": r.price, "outcome": r.outcome,
                       "bids": by_store.get(r.store_id, [])})
    focus = next(t for t, e in entry_of.items() if e == FOCUS)
    return {"seed": seed, "focus": focus, "rounds": rounds, "pop": pop, "zstores": zstores,
            "paid": res.paid, "customers": cust, "entry": entry_of,
            "stores": {t: [sid for sid, o in owner.items() if o == t] for t in agents},
            "errors": res.agent_errors, "refused": res.refused_bids,
            "ms": {t: (a.ms, a.calls, a.ms_max) for t, a in agents.items()}}


def run(focus: dict, field: str, game_map: str, auction: str, games: int, seed: str, workers: int = 4,
        ticks: int = 500, first: int = 0, extra: dict | None = None) -> list[dict]:
    params = merged_params({"map": game_map, "playingTicks": ticks, "auctionStrategy": AUCTIONS[auction],
                            "announceLength": False, "auctionRoundDurationSeconds": 2, **(extra or {})})
    seats = expand_roster([{"kind": "spicebot", "label": FOCUS}, *FIELDS[field]])
    cell = f"{field}:{game_map}:{auction}"
    jobs = [{"seed": f"{seed}/{cell}/{ticks}/g{i}", "seats": seats, "params": params, "focus": focus}
            for i in range(first, first + games)]
    if workers <= 1:
        return [auction_only(j) for j in jobs]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(auction_only, jobs))


if __name__ == "__main__":
    focus = json.loads(sys.argv[1])
    field, game_map, auction = sys.argv[2].split(":")
    games = int(sys.argv[3])
    seed = sys.argv[4]
    t0 = time.time()
    out = run(focus, field, game_map, auction, games, seed)
    print(f"{time.time() - t0:.1f}s", file=sys.stderr)
    json.dump(out, open(sys.argv[5], "w"))
