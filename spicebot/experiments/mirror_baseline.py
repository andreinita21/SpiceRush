#!/usr/bin/env python3
"""Baseline against copies of itself in the in-process rules engine (PLAYING phase only).

The Default map is taken from the recorded server trace; every team gets two random stores,
which stands in for the auction that the in-process simulator does not model yet.

    uv run python experiments/mirror_baseline.py --ticks 50 --teams 8 --seed 1
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

from spicebot.config import load_settings
from spicebot.core.model import AuctionRules
from spicebot.rules.engine import Store, Supplier, World, Zone
from spicebot.runtime.state import beliefs_from
from spicebot.sim.adapter import apply, observe
from spicebot.strategy.baseline import BaselineAgent, BaselineConfig

TRACE = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "e2_server_trace.json"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ticks", type=int, default=50)
    ap.add_argument("--teams", type=int, default=8)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--stores-per-team", type=int, default=2)
    ap.add_argument("--balance", type=int, default=100_000)
    ap.add_argument("--set", action="append", default=[], metavar="KEY=VALUE", help="override a [strategy.baseline] value")
    args = ap.parse_args()

    settings = load_settings("simulation", env={})
    strategy = {**settings.strategy, "baseline": {**settings.strategy["baseline"]}}
    for item in args.set:
        key, _, raw = item.partition("=")
        strategy["baseline"][key] = json.loads(raw)
    params = beliefs_from(settings.overrides, settings.priors)
    setup = json.loads(TRACE.read_text())["setup"]
    rng = random.Random(args.seed)
    teams = [f"T{i}" for i in range(args.teams)]
    ids = [s["id"] for s in setup["stores"]]
    rng.shuffle(ids)
    owner = {sid: teams[i % len(teams)] for i, sid in enumerate(ids[: args.stores_per_team * len(teams)])}
    world = World(
        params,
        playing_ticks=args.ticks,
        zones=[Zone(z["id"], z["name"], z["population"], tuple(z["stores"])) for z in setup["zones"]],
        stores=[Store(s["id"], s["name"], s["capacity"], owner.get(s["id"]), params.initial_rating) for s in setup["stores"]],
        suppliers=[Supplier(s["id"], s["name"], s["price"], s["capacity"]) for s in setup["suppliers"]],
        balances=dict.fromkeys(teams, args.balance),
    )
    rules = AuctionRules(args.balance, 10, 250, 500, args.stores_per_team, 1, 1_000_000)
    agents = {t: BaselineAgent(BaselineConfig.from_strategy(strategy)) for t in teams}
    rejected = wasted = short = sold = 0
    while not world.finished:
        order = teams[:]
        rng.shuffle(order)  # request arrival order is arbitrary on the real server
        for team in order:
            rejected += len(apply(world, team, agents[team].actions(observe(world, team, auction=rules))))
        report = world.step()
        for st in report.stores.values():
            wasted += st.wasted
            sold += st.sold
            short += st.willing > 0 and st.sold < params.fulfillment_target * st.willing
    scores = sorted((world.score(t) for t in teams), reverse=True)
    ratings = sorted(round(s.rating, 2) for s in world.stores.values() if s.owner)
    print(json.dumps({
        "ticks": args.ticks, "teams": args.teams, "seed": args.seed, "overrides": args.set,
        "profit_mean": round(sum(scores) / len(scores) - args.balance), "profit_min": scores[-1] - args.balance,
        "profit_max": scores[0] - args.balance, "rejected_actions": rejected, "units_sold": sold, "units_wasted": wasted,
        "store_ticks_below_fulfilment_target": short, "rating_min": ratings[0], "rating_max": ratings[-1],
    }))


if __name__ == "__main__":
    main()
