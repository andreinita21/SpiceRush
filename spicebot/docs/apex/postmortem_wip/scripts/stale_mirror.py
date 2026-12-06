"""What a contracts mirror that is one tick old does to a need-based opponent (simulator).

On a real server the live bot decides `event_grace_ms` after the tick event with the contracts it
has; when the tick's contracts event is later than that, the mirror is the previous tick's and does
not contain what the bot ordered during the previous tick. Here the focus agent gets, with
probability P at each playing tick, the contracts of its previous observation instead of the
current ones. Every other seat is fresh and sees the truth.

usage: PYTHONPATH=src:. python stale_mirror.py NAME FIELD SEED GAMES P [P ...]
"""
from __future__ import annotations

import dataclasses
import random
import sys
from collections import Counter

from arena.core import base_settings, build_agent, game_params, make_map, merged_params
from arena.duel import FIELDS
from arena.fastsim import expand_roster
from spicebot.core.model import AuctionRules, CancelContract, SubmitContract
from spicebot.rules.engine import Limits
from spicebot.runtime.state import beliefs_from
from spicebot.sim.auction import SEQUENTIAL
from spicebot.sim.game import GameConfig, run_game


class StaleMirror:
    def __init__(self, inner, p: float, rng: random.Random) -> None:
        self.inner, self.name, self.p, self.rng = inner, inner.name, p, rng
        self.prev = None
        self.rows: list[dict] = []
        self.stale_ticks = 0

    def auction_bid(self, obs, rnd, *, final):
        return self.inner.auction_bid(obs, rnd, final=final)

    def actions(self, obs):
        seen = obs
        if obs.phase == "PLAYING":
            if self.prev is not None and obs.tick > 0 and self.rng.random() < self.p:
                seen = dataclasses.replace(obs, contracts=self.prev)
                self.stale_ticks += 1
            self.prev = obs.contracts
        acts = list(self.inner.actions(seen))
        if obs.phase == "PLAYING":
            c = Counter(type(a).__name__ for a in acts)
            self.rows.append({"tick": obs.tick, "balance": obs.balance, "live": len(obs.contracts),
                              "orders": c.get("SubmitContract", 0), "cancels": c.get("CancelContract", 0),
                              "units": sum(k.qty for k in obs.contracts),
                              "spend": sum(a.cost for a in acts if isinstance(a, SubmitContract)),
                              "score": next((s.score for s in obs.standings if s.team == obs.me), None)})
        return acts


def main() -> None:
    name, field, seed, games = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
    ps = [float(x) for x in sys.argv[5:]]
    ticks = 500
    settings = base_settings()
    p = merged_params({"map": "sunday40", "playingTicks": ticks, "auctionStrategy": "SEQUENTIAL", "auctionRoundDurationSeconds": 2})
    seats = expand_roster([{"kind": "opponent", "name": name, "label": "Focus"}, *FIELDS[field]])
    truth = game_params(p)
    beliefs = beliefs_from(settings.overrides, settings.priors)
    sim = settings.simulation
    rules = AuctionRules(int(p["startingBalance"]), 2, int(p["auctionPollIntervalMs"]), int(p["auctionBidCooldownMs"]),
                         int(p["auctionMaxStoresPerTeam"]), sim.min_bid, sim.max_bid)
    config = GameConfig(params=truth, playing_ticks=ticks, rules=rules, auction_strategy=SEQUENTIAL, reveal_game_length=False,
                        limits=Limits(sim.max_live_contracts, sim.max_total_contracts), beliefs=beliefs, membership_known=True)
    strategy = dict(settings.strategy)
    for g in range(games):
        gseed = f"{seed}/g{g}"
        for prob in ps:
            rng = random.Random(f"{gseed}/seats")
            order = list(range(len(seats)))
            rng.shuffle(order)
            game_map = make_map(p, len(seats), gseed)
            agents = {}
            focus = None
            for idx in order:
                seat = seats[idx]
                agent = build_agent(seat["spec"], strategy, random.Random(f"{gseed}/agent/{idx}"))
                if seat["entry"] == "Focus":
                    agent = focus = StaleMirror(agent, prob, random.Random(f"{gseed}/stale/{prob}"))
                agents[seat["team"]] = agent
            result = run_game(game_map, agents, config, random.Random(f"{gseed}/game"))
            me = result.teams["Focus"]
            rows = focus.rows
            idle = [r["tick"] for r in rows if r["live"] == 0 and r["orders"] == 0]
            path = {t: rows[t]["score"] for t in (60, 90, 120, 150, 200, 300, 499) if t < len(rows)}
            peak = max(r["units"] for r in rows)
            wasted = me.units_wasted
            print(f"game {g} p={prob:4.2f}: rank={me.rank:2d} score={me.score:8d} paid={me.paid_at_auction} stale_ticks={focus.stale_ticks:3d} "
                  f"orders={sum(r['orders'] for r in rows)} cancels={sum(r['cancels'] for r in rows)} spend={sum(r['spend'] for r in rows)} "
                  f"peak_units={peak} sold={me.units_sold} wasted={wasted} idle_ticks={len(idle)} first_idle={idle[:1]} rej={me.rejected_actions} err={me.agent_errors} path={path}",
                  flush=True)


main()
