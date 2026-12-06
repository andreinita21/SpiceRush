"""Play N consecutive simulated games with ONE agent object in the focus seat (as a live bot with
lifecycle.forever does), every other seat fresh; report the focus seat per game."""
from __future__ import annotations
import json, random, sys
from collections import Counter
from arena.core import base_settings, build_agent, game_params, make_map, merged_params
from arena.duel import FIELDS
from arena.fastsim import expand_roster
from spicebot.core.model import AuctionRules, SubmitContract
from spicebot.rules.engine import Limits
from spicebot.runtime.state import beliefs_from
from spicebot.sim.auction import SEQUENTIAL
from spicebot.sim.game import GameConfig, run_game


class Recorder:
    def __init__(self, inner):
        self.inner, self.name, self.rows = inner, inner.name, []

    def auction_bid(self, obs, rnd, *, final):
        return self.inner.auction_bid(obs, rnd, final=final)

    def actions(self, obs):
        acts = list(self.inner.actions(obs))
        if obs.phase == "PLAYING":
            c = Counter(type(a).__name__ for a in acts)
            self.rows.append({"tick": obs.tick, "balance": obs.balance, "live": len(obs.contracts), "orders": c.get("SubmitContract", 0),
                              "durs": sorted({a.duration for a in acts if isinstance(a, SubmitContract)}),
                              "submitted": getattr(self.inner, "_submitted", None),
                              "stores": {sid: (o.stock, o.price, round(obs.stores[sid].rating, 3)) for sid, o in obs.own.items()},
                              "score": next((s.score for s in obs.standings if s.team == obs.me), None)})
        return acts


def main():
    name, field, seed, games = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
    ticks = 500
    settings = base_settings()
    p = merged_params({"map": "sunday40", "playingTicks": ticks, "auctionStrategy": "SEQUENTIAL", "auctionRoundDurationSeconds": 2})
    roster = [{"kind": "opponent", "name": name, "label": "Focus"}, *FIELDS[field]]
    seats = expand_roster(roster)
    truth = game_params(p)
    beliefs = beliefs_from(settings.overrides, settings.priors)
    sim = settings.simulation
    rules = AuctionRules(int(p["startingBalance"]), 2, int(p["auctionPollIntervalMs"]), int(p["auctionBidCooldownMs"]),
                         int(p["auctionMaxStoresPerTeam"]), sim.min_bid, sim.max_bid)
    config = GameConfig(params=truth, playing_ticks=ticks, rules=rules, auction_strategy=SEQUENTIAL, reveal_game_length=False,
                        limits=Limits(sim.max_live_contracts, sim.max_total_contracts), beliefs=beliefs, membership_known=True)
    strategy = dict(settings.strategy)
    focus = None
    for g in range(games):
        gseed = f"{seed}/g{g}"
        rng = random.Random(f"{gseed}/seats")
        order = list(range(len(seats)))
        rng.shuffle(order)
        game_map = make_map(p, len(seats), gseed)
        agents = {}
        for idx in order:
            seat = seats[idx]
            if seat["entry"] == "Focus":
                if focus is None:
                    focus = Recorder(build_agent(seat["spec"], strategy, random.Random(f"{seed}/agent/focus")))
                focus.rows = []
                agents[seat["team"]] = focus
            else:
                agents[seat["team"]] = build_agent(seat["spec"], strategy, random.Random(f"{gseed}/agent/{idx}"))
        result = run_game(game_map, agents, config, random.Random(f"{gseed}/game"))
        me = result.teams["Focus"]
        rows = focus.rows
        idle = sum(1 for r in rows if r["live"] == 0 and r["orders"] == 0)
        first_durs = [r["durs"] for r in rows[:6]]
        cross = next((r["tick"] for r in rows if (r["submitted"] or 0) >= 4000), None)
        last_order = max((r["tick"] for r in rows if r["orders"]), default=None)
        empty = sum(1 for r in rows if r["stores"] and all(v[0] <= 0 for v in r["stores"].values()))
        path = {t: rows[t]["score"] for t in (60, 90, 120, 150, 200, 300, 400, 499) if t < len(rows)}
        print(f"   allowance crossed at tick {cross}; last order at tick {last_order}; ticks with every shelf empty {empty}; score path {path}", flush=True)
        print(f"game {g}: rank={me.rank} score={me.score} paid={me.paid_at_auction} cust={me.customers:.0f} rej={me.rejected_actions} err={me.agent_errors} "
              f"orders={sum(r['orders'] for r in rows)} submitted_total={rows[-1]['submitted']} idle_ticks={idle} bal@0={rows[0]['balance']} "
              f"score@50={rows[50]['score']} score@100={rows[100]['score']} score@150={rows[150]['score']} first_durs={first_durs}", flush=True)

main()
