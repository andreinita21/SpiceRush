# ruff: noqa
"""Auction check of a practice match: the clones bid in the real order of the stores, every team in
its real seat, and the outcome is compared with the real auction.

    PYTHONPATH=src python experiments/realfield/auction_check.py game13 [--seeds 10] [--seed realfield-dev] [--random-order]

Per team: stores won, price paid, customers at equal ratings once the auction is over (zone
population over the owned stores of the zone), real against the mean of the simulated auctions.
Per third of the auction: the sum of the closing prices; stores without a bid; stores sold under
1,000. Our own seats are played by the arena bots named in OURS (what ran there, or the nearest).
"""
import argparse, collections, os, random, statistics as st, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, ROOT, os.path.join(ROOT, "src")]

import extract  # noqa: E402
from replay import MATCHES  # noqa: E402
from arena.core import base_settings, build_agent, game_params, make_map, merged_params  # noqa: E402
from spicebot.core.model import AuctionRules  # noqa: E402
from spicebot.rules.engine import Limits, World  # noqa: E402
from spicebot.runtime.state import beliefs_from  # noqa: E402
from spicebot.sim.auction import run_auction  # noqa: E402
from spicebot.sim.opponents import realfield  # noqa: E402

#: What played our seats: enhanced_v2 / adaptive in games 7 and 12, the OpenAI plans in 13, enhanced_v3-like in 17.
OURS = {
    "game7": {"Byte M3 Pro": {"kind": "spicebot", "strategy": "enhanced_v2"}},
    "game12": {"Byte M3 Pro": {"kind": "spicebot", "strategy": "enhanced_v2"},
               "Byte M3 Pro 2": {"kind": "spicebot", "strategy": "adaptive"}},
    "game13": {"Byte M3 Pro": {"kind": "opponent", "name": "gpt62_apex_v2"},
               "Byte M3 Pro 2": {"kind": "opponent", "name": "gpt62_blackout_v2"}},
    "game17": {"Byte M3 Pro": {"kind": "spicebot", "strategy": "enhanced_v2"}},
}


class _FixedFirstShuffle(random.Random):
    """A Random whose first shuffle puts the list in a given order (the real order of the rounds)."""

    def __init__(self, seed, first):
        super().__init__(seed)
        self._first = first

    def shuffle(self, x):
        if self._first is not None:
            rank = {v: i for i, v in enumerate(self._first)}
            x.sort(key=lambda v: rank.get(v, 10 ** 9))
            self._first = None
            return
        super().shuffle(x)


def customers(world_owner, zones, zs, sz):
    out = collections.Counter()
    for sid, team in world_owner.items():
        if team:
            out[team] += sum(zones[z] / max(1, sum(1 for s in zs[z] if world_owner.get(s))) for z in sz[sid])
    return out


def play(match, seed, random_order=False):
    folder, map_name = MATCHES[match]
    data = extract.load(os.path.join(ROOT, "battles", "exports", folder))
    clones = dict(realfield.REAL_TEAMS[match])
    settings = base_settings()
    p = merged_params({"map": map_name, "playingTicks": 500, "auctionRoundDurationSeconds": 10})
    game_map = make_map(p, len(data["teams"]), "replay")
    truth = game_params(p)
    beliefs = beliefs_from(settings.overrides, settings.priors)
    sim = settings.simulation
    rules = AuctionRules(int(p["startingBalance"]), int(p["auctionRoundDurationSeconds"]), int(p["auctionPollIntervalMs"]),
                         int(p["auctionBidCooldownMs"]), int(p["auctionMaxStoresPerTeam"]), sim.min_bid, sim.max_bid)
    zones, stores, suppliers = game_map.fresh(truth.initial_rating)
    teams = [t["team"] for t in data["teams"]]
    world = World(truth, playing_ticks=500, zones=zones, stores=stores, suppliers=suppliers,
                  balances={t: int(p["startingBalance"]) for t in teams},
                  limits=Limits(sim.max_live_contracts, sim.max_total_contracts))
    strategy = dict(settings.strategy)
    agents = {}
    for team in teams:
        spec = OURS[match].get(team) or ({"kind": "opponent", "name": clones[team]} if clones.get(team) else None)
        if spec is None:  # an idle seat (a team that never bid)
            spec = {"kind": "opponent", "name": "real_idle"}
        agents[team] = build_agent(spec, strategy, random.Random(f"{seed}/agent/{team}"))
    real_order = [int(r["STORE_ID"]) for r in data["rounds"]]
    rng = random.Random(f"{seed}/auction") if random_order else _FixedFirstShuffle(f"{seed}/auction", real_order)
    result = run_auction(world, agents, rules, rng, beliefs=beliefs)
    owner = {str(sid): s.owner for sid, s in world.stores.items()}
    cust = customers(owner, data["zones"], data["zs"], data["sz"])
    by_team = {t: dict(stores=sum(1 for o in owner.values() if o == t), paid=result.paid.get(t, 0), customers=cust.get(t, 0.0),
                       errors=result.agent_errors.get(t, 0)) for t in teams}
    closing = [r.price if r.winner else 0 for r in result.rounds]
    if os.environ.get("RF_ROUNDS"):
        print(" ".join(f"{world.stores[r.store_id].name[-4:]}:{(r.winner or '-')[:8]}:{r.price}" for r in result.rounds))
    return data, by_team, closing


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("match", choices=sorted(MATCHES))
    ap.add_argument("--seeds", type=int, default=10)
    ap.add_argument("--seed", default="realfield-dev")
    ap.add_argument("--random-order", action="store_true")
    args = ap.parse_args()
    runs = []
    for i in range(args.seeds):
        data, by_team, closing = play(args.match, f"{args.seed}/{args.match}/auction/{i}", args.random_order)
        runs.append((by_team, closing))
    real_owner = data["owner"]
    real_cust = customers(real_owner, data["zones"], data["zs"], data["sz"])
    real_paid = collections.Counter()
    real_closing = []
    for r in data["rounds"]:
        bid = int(r["WINNING_BID"] or 0) if r["WINNER_TEAM_ID"] else 0
        real_closing.append(bid)
        if r["WINNER_TEAM_ID"]:
            real_paid[data["names"][r["WINNER_TEAM_ID"]]] += bid
    clones = dict(realfield.REAL_TEAMS[args.match])
    print(f"{args.match}: auction check, {args.seeds} auction(s) '{args.seed}', {'random' if args.random_order else 'real'} order of the stores")
    print("rk team           seat                 stores r/s   paid real -> sim (sd)        customers real -> sim (sd)")
    for t in data["teams"]:
        team = t["team"]
        seat = clones.get(team) or (OURS[args.match].get(team, {}).get("name") or OURS[args.match].get(team, {}).get("strategy") or "idle")
        stores = [r[0][team]["stores"] for r in runs]
        paid = [r[0][team]["paid"] for r in runs]
        cust = [r[0][team]["customers"] for r in runs]
        errs = sum(r[0][team]["errors"] for r in runs)
        rs = sum(1 for o in real_owner.values() if o == team)
        print(f"{t['rank']:2d} {team[:14]:14s} {str(seat)[:20]:20s} {rs}/{st.fmean(stores):.1f}  {real_paid[team]:7,d} -> {st.fmean(paid):7,.0f} ({st.pstdev(paid):6,.0f})"
              f"   {real_cust[team]:4.0f} -> {st.fmean(cust):4.0f} ({st.pstdev(cust):3.0f})" + (f"  !! {errs} errors" if errs else ""))
    n = len(real_closing)
    thirds = [(0, n // 3), (n // 3, 2 * n // 3), (2 * n // 3, n)]
    print("closing prices, sum by third of the auction (real -> sim mean):",
          " | ".join(f"rounds {a + 1}-{b}: {sum(real_closing[a:b]):,} -> {st.fmean(sum(c[a:b]) for _, c in runs):,.0f}" for a, b in thirds))
    print(f"total paid: {sum(real_closing):,} -> {st.fmean(sum(c) for _, c in runs):,.0f}; "
          f"stores without a winner: {sum(1 for x in real_closing if x == 0)} -> {st.fmean(sum(1 for x in c if x == 0) for _, c in runs):.1f}; "
          f"sold under 1,000: {sum(1 for x in real_closing if 0 < x < 1000)} -> {st.fmean(sum(1 for x in c if 0 < x < 1000) for _, c in runs):.1f}")
    top = [t["team"] for t in data["teams"][:4]]
    print("top four, customers real -> sim: " + ", ".join(f"{t} {real_cust[t]:.0f} -> {st.fmean(r[0][t]['customers'] for r in runs):.0f}" for t in top))


if __name__ == "__main__":
    main()
