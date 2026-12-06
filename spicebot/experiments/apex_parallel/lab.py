"""Auction laboratory for the apex_predator parallel module (docs/apex/parallel.md).

Plays exactly the games of arena/duel.py (same seeds, seats, maps, random numbers) but can stop
after the auction and records what happened in it: every bid attempt, every round's outcome, and
what each team ended with. Analysis only; nothing here is on the bot's path.

    PYTHONPATH=src python -m experiments.apex_parallel.lab --field arena20 --map generated --games 40 --seed parallel-dev
"""

from __future__ import annotations

import argparse
import json
import random
import statistics
import sys
import time
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from typing import Any

from arena.core import base_settings, build_agent, game_params, make_map, merged_params
from arena.duel import FIELDS, FOCUS
from arena.fastsim import expand_roster

from spicebot.core.model import AuctionRules, Observation, RoundInfo
from spicebot.rules.engine import Limits, World
from spicebot.runtime.state import beliefs_from
from spicebot.sim.auction import SEQUENTIAL, ZONE_PARALLEL, run_auction, zone_batches
from spicebot.sim.game import GameConfig, run_game


class Recorder:
    """Wraps an agent and notes every answer it gives during the auction."""

    def __init__(self, agent: Any, team: str, log: list[dict[str, Any]]) -> None:
        self._agent, self._team, self._log = agent, team, log
        self.name = getattr(agent, "name", type(agent).__name__)

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        amount = self._agent.auction_bid(obs, rnd, final=final)
        if amount is not None:
            self._log.append({"team": self._team, "store": rnd.store_id, "amount": amount, "final": final,
                              "high": rnd.high_bid, "leader": rnd.leader, "closed": obs.rounds_closed,
                              "balance": obs.balance})
        return amount

    def actions(self, obs: Observation) -> Any:
        return self._agent.actions(obs)

    def __getattr__(self, item: str) -> Any:
        return getattr(self._agent, item)


def setup(job: dict[str, Any]) -> tuple[Any, dict[str, Any], GameConfig, dict[str, dict[str, Any]], list[dict[str, Any]]]:
    """The map, agents and configuration of arena.fastsim.play_one for ``job``, agents wrapped."""
    settings = base_settings()
    p = merged_params(job["params"])
    seats = job["seats"]
    seed = job["seed"]
    rng = random.Random(f"{seed}/seats")
    order = list(range(len(seats)))
    rng.shuffle(order)
    game_map = make_map(p, len(seats), job["map_seed"])
    truth = game_params(p)
    beliefs = beliefs_from(settings.overrides, settings.priors)
    sim = settings.simulation
    rules = AuctionRules(int(p["startingBalance"]), int(p["auctionRoundDurationSeconds"]), int(p["auctionPollIntervalMs"]),
                         int(p["auctionBidCooldownMs"]), int(p["auctionMaxStoresPerTeam"]), sim.min_bid, sim.max_bid)
    config = GameConfig(params=truth, playing_ticks=int(p["playingTicks"]), rules=rules,
                        auction_strategy=ZONE_PARALLEL if p["auctionStrategy"] == "ZONE_PARALLEL" else SEQUENTIAL,
                        reveal_game_length=bool(p["announceLength"]),
                        limits=Limits(sim.max_live_contracts, sim.max_total_contracts), beliefs=beliefs,
                        membership_known=True)
    strategy = dict(settings.strategy)
    agents: dict[str, Any] = {}
    team_of: dict[str, dict[str, Any]] = {}
    log: list[dict[str, Any]] = []
    for idx in order:
        seat = seats[idx]
        agent = build_agent(seat["spec"], strategy, random.Random(f"{seed}/agent/{idx}"))
        agents[seat["team"]] = Recorder(agent, seat["team"], log)
        team_of[seat["team"]] = seat
    return game_map, agents, config, team_of, log


def customers_at_start(world: World) -> dict[str, float]:
    out: dict[str, float] = defaultdict(float)
    for zone in world.zones:
        owned = [world.stores[i] for i in zone.store_ids if world.stores[i].owner is not None]
        for store in owned:
            out[store.owner] += zone.population / len(owned)
    return out


def store_customers(world: World) -> dict[int, float]:
    out: dict[int, float] = defaultdict(float)
    for zone in world.zones:
        owned = [world.stores[i] for i in zone.store_ids if world.stores[i].owner is not None]
        for store in owned:
            out[store.id] += zone.population / len(owned)
    return out


def auction_only(job: dict[str, Any]) -> dict[str, Any]:
    """One auction (no playing ticks) with the focus seat played by ``job['focus']``."""
    started = time.perf_counter()
    seats = [dict(s) for s in job["seats"]]
    for s in seats:
        if s["entry"] == FOCUS:
            s["spec"] = job["focus"]
    game_map, agents, config, team_of, log = setup({**job, "seats": seats})
    zones, stores, suppliers = game_map.fresh(config.params.initial_rating)
    world = World(config.params, playing_ticks=config.playing_ticks, zones=zones, stores=stores, suppliers=suppliers,
                  balances=dict.fromkeys(agents, config.rules.starting_balance), limits=config.limits)
    result = run_auction(world, agents, config.rules, random.Random(f"{job['seed']}/game"),
                         strategy=config.auction_strategy, reveal_game_length=config.reveal_game_length,
                         membership_known=config.membership_known, beliefs=config.beliefs)
    lots = zone_batches(world, list(world.stores)) if config.auction_strategy == ZONE_PARALLEL else [[r.store_id] for r in result.rounds]
    lot_of = {sid: i for i, lot in enumerate(lots) for sid in lot}
    cust = customers_at_start(world)
    per_store = store_customers(world)
    solo = {s.id: sum(z.population for z in world.zones if s.id in z.store_ids) for s in world.stores.values()}
    teams = {t: {"entry": team_of[t]["entry"], "stores": len(world.stores_of(t)), "paid": result.paid[t],
                 "customers": cust.get(t, 0.0), "errors": result.agent_errors[t], "refused": result.refused_bids[t]}
             for t in agents}
    rounds = [{"store": r.store_id, "lot": lot_of.get(r.store_id), "high": r.high_bid, "leader": r.leader,
               "winner": r.winner, "price": r.price, "bids": r.bids, "outcome": r.outcome,
               "customers": per_store.get(r.store_id, 0.0), "solo": solo[r.store_id]} for r in result.rounds]
    return {"index": job["index"], "seed": job["seed"], "teams": teams, "rounds": rounds, "lots": lots, "log": log,
            "zones": [{"id": z.id, "pop": z.population, "stores": list(z.store_ids)} for z in world.zones],
            "wall_s": round(time.perf_counter() - started, 2)}


def full_game(job: dict[str, Any]) -> dict[str, Any]:
    """One whole game with the focus seat played by ``job['focus']``; returns every team's row."""
    started = time.perf_counter()
    seats = [dict(s) for s in job["seats"]]
    for s in seats:
        if s["entry"] == FOCUS:
            s["spec"] = job["focus"]
    game_map, agents, config, team_of, log = setup({**job, "seats": seats})
    result = run_game(game_map, agents, config, random.Random(f"{job['seed']}/game"))
    rows = [{"team": t.team, "entry": team_of[t.team]["entry"], "rank": t.rank, "score": t.score,
             "dnq": t.classification is not None, "stores": t.stores, "paid": t.paid_at_auction,
             "customers": t.customers, "errors": t.agent_errors, "rejected": t.rejected_actions}
            for t in result.ranking()]
    rounds = [{"store": r.store_id, "high": r.high_bid, "leader": r.leader, "winner": r.winner, "price": r.price,
               "bids": r.bids, "outcome": r.outcome} for r in result.auction.rounds]
    return {"index": job["index"], "seed": job["seed"], "rows": rows, "rounds": rounds, "log": log,
            "wall_s": round(time.perf_counter() - started, 2)}


def jobs_for(field: str, game_map: str, auction: str, games: int, seed: str, focus: dict[str, Any], ticks: int = 500,
             extra: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """The jobs arena.apex_bench would play for this cell (same seed string, so the same games)."""
    params = merged_params({"map": game_map, "playingTicks": ticks, "auctionStrategy": auction,
                            "announceLength": False, "auctionRoundDurationSeconds": 2, **(extra or {})})
    seats = expand_roster([{"kind": "spicebot", "label": FOCUS}, *FIELDS[field]])
    return [{"index": i, "seed": f"{seed}/g{i}", "map_seed": f"{seed}/g{i}", "seats": seats, "params": params,
             "focus": focus} for i in range(games)]


def run(jobs: list[dict[str, Any]], workers: int, fn: Any = auction_only) -> list[dict[str, Any]]:
    if workers <= 1:
        return [fn(j) for j in jobs]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(fn, jobs))


def main() -> int:
    ap = argparse.ArgumentParser(description="Auction-only games: what a field does in a parallel auction")
    ap.add_argument("--focus", default='{"kind": "spicebot", "strategy": "enhanced_v3"}')
    ap.add_argument("--field", default="arena20", choices=sorted(FIELDS))
    ap.add_argument("--map", default="generated")
    ap.add_argument("--auction", default="ZONE_PARALLEL")
    ap.add_argument("--games", type=int, default=20)
    ap.add_argument("--seed", default="parallel-dev")
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--round-seconds", type=int, default=2)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    cell = f"{args.field}:{args.map}:{'par' if args.auction == 'ZONE_PARALLEL' else 'seq'}"
    jobs = jobs_for(args.field, args.map, args.auction, args.games, f"{args.seed}/{cell}/500", json.loads(args.focus),
                    extra={"auctionRoundDurationSeconds": args.round_seconds})
    started = time.time()
    recs = run(jobs, args.workers)
    by_entry: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for rec in recs:
        for row in rec["teams"].values():
            by_entry[row["entry"]].append(row)
    print(f"{cell}: {len(recs)} auctions in {time.time() - started:.0f} s")
    print(f"{'entry':28s} {'n':>4s} {'stores':>6s} {'cust':>6s} {'paid':>7s} {'/cust':>6s} {'none':>5s}")
    for entry, rows in sorted(by_entry.items(), key=lambda kv: -statistics.fmean(r["customers"] for r in kv[1])):
        cust = statistics.fmean(r["customers"] for r in rows)
        paid = statistics.fmean(r["paid"] for r in rows)
        print(f"{entry:28s} {len(rows):4d} {statistics.fmean(r['stores'] for r in rows):6.2f} {cust:6.0f} {paid:7.0f} "
              f"{paid / cust if cust else 0:6.0f} {sum(r['stores'] == 0 for r in rows):5d}")
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            json.dump(recs, fh)
    return 0


if __name__ == "__main__":
    sys.exit(main())
