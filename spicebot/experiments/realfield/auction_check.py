# ruff: noqa
"""Auction check of a practice match: the clones bid in the real order of the stores, every team in
its real seat, and the outcome is compared with the real auction.

    PYTHONPATH=src python experiments/realfield/auction_check.py game13 [--seeds 10] [--seed realfield-dev] [--random-order]

Per team: stores won, price paid, customers at equal ratings once the auction is over (zone
population over the owned stores of the zone), real against the mean of the simulated auctions.
Per third of the auction: the sum of the closing prices; stores without a bid; stores sold under
1,000. Our own seats are played by the arena bots named in OURS (what ran there, or the nearest).
"""
import argparse, collections, csv, os, random, statistics as st, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, ROOT, os.path.join(ROOT, "src")]

import extract  # noqa: E402
from replay import MATCHES, OUR_SEATS as OURS  # noqa: E402
from arena.core import base_settings, build_agent, game_params, make_map, merged_params  # noqa: E402
from spicebot.core.model import AuctionRules  # noqa: E402
from spicebot.rules.engine import Limits, World  # noqa: E402
from spicebot.runtime.state import beliefs_from  # noqa: E402
from spicebot.sim.auction import run_auction  # noqa: E402
from spicebot.sim.opponents import realfield  # noqa: E402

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


class ScriptedSeat:
    """One of our seats replaying its accepted bids of the real game: the same amount on the same store
    in the slice of the round where it was made (a bid that is no longer above the visible price is not
    sent). Isolates the clones from our bots' differences in the simulated auction."""

    def __init__(self, bids):
        self._bids = bids  # store id -> [(slice, amount)]
        self._slice = 0
        self._sent = set()

    def auction_slice(self, index, slices):
        self._slice = index
        return True

    def auction_bid(self, obs, rnd, *, final):
        for k, (at, amount) in enumerate(self._bids.get(rnd.store_id, ())):
            if (rnd.store_id, k) in self._sent or at > self._slice:
                continue
            self._sent.add((rnd.store_id, k))
            if amount > rnd.high_bid and rnd.leader != obs.me:
                return amount
        return None

    def actions(self, obs):
        return []


def scripted_bids(match, team):
    """The real accepted bids of a team: store id -> [(slice of the 10 s round, amount)]."""
    import timing  # noqa: PLC0415 (analysis helper of this folder)

    folder = os.path.join(ROOT, "battles", "exports", timing.MATCHES[match], "db")
    rows = lambda n: list(csv.DictReader(open(os.path.join(folder, n), newline="", encoding="utf-8")))  # noqa: E731
    names = {r["ID"]: r["NAME"] for r in rows("teams.csv")}
    rounds = {r["ID"]: r for r in rows("auction_rounds.csv")}
    out = collections.defaultdict(list)
    for b in sorted(rows("auction_bids.csv"), key=lambda b: int(b["ID"])):
        if names.get(b["TEAM_ID"]) != team:
            continue
        r = rounds[b["ROUND_ID"]]
        seconds = (timing.ts(b["TIMESTAMP"]) - timing.ts(r["START_TIME"])).total_seconds()
        out[int(r["STORE_ID"])].append((min(39, max(0, int(seconds / 0.25))), int(b["AMOUNT"])))
    return out


SCRIPT_OURS = os.environ.get("RF_SCRIPT_OURS") == "1"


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
        if SCRIPT_OURS and team in OURS[match]:
            agents[team] = ScriptedSeat(scripted_bids(match, team))
    real_order = [int(r["STORE_ID"]) for r in data["rounds"]]
    rng = random.Random(f"{seed}/auction") if random_order else _FixedFirstShuffle(f"{seed}/auction", real_order)
    result = run_auction(world, agents, rules, rng, beliefs=beliefs)
    owner = {str(sid): s.owner for sid, s in world.stores.items()}
    cust = customers(owner, data["zones"], data["zs"], data["sz"])
    by_team = {t: dict(stores=sum(1 for o in owner.values() if o == t), paid=result.paid.get(t, 0), customers=cust.get(t, 0.0),
                       errors=result.agent_errors.get(t, 0)) for t in teams}
    closing = [(r.store_id, r.winner, r.price if r.winner else 0) for r in result.rounds]
    if os.environ.get("RF_ROUNDS"):
        real = {int(r["STORE_ID"]): (data["names"].get(r["WINNER_TEAM_ID"], "-"), int(r["WINNING_BID"] or 0)) for r in data["rounds"]}
        for i, r in enumerate(result.rounds, 1):
            w, b = real.get(r.store_id, ("?", 0))
            print(f"R{i:02d} s{r.store_id:<4d} sim {(r.winner or '-')[:14]:14s} {r.price:7,d} | real {w[:14]:14s} {b:7,d}")
    return data, by_team, closing


BLOCKS = ((1, 10), (11, 26), (27, 40))


def store_quality(data):
    """Customers at equal ratings with every store sold, as a share of the best store's."""
    nominal = {s: sum(data["zones"][z] / max(1, len(data["zs"][z])) for z in zs) for s, zs in data["sz"].items()}
    best = max(nominal.values())
    return {s: v / best for s, v in nominal.items()}


def clone_price(rounds, data, ours):
    """Credits per customer (equal ratings once the auction is over) over the stores the clones won,
    our seats' stores left out: the price of a customer to the rest of the field."""
    owner = {str(sid): w for sid, w, _ in rounds}
    paid = cust = 0.0
    for sid, w, p in rounds:
        if w and w not in ours:
            paid += p
            cust += sum(data["zones"][z] / max(1, sum(1 for s2 in data["zs"][z] if owner.get(s2))) for z in data["sz"][str(sid)])
    return paid, cust


def block_stats(rounds, data):
    """Per block of rounds: sum of closing prices, customers bought (at equal ratings once the auction is
    over) and customers per 1,000 credits; per team: the rounds of its purchases; and the number of teams
    still without a store with at least half the budget at the start of rounds 11, 27 and 34."""
    owner = {str(sid): w for sid, w, _ in rounds}
    cust = {str(sid): sum(data["zones"][z] / max(1, sum(1 for s2 in data["zs"][z] if owner.get(s2))) for z in data["sz"][str(sid)])
            for sid, w, _ in rounds if w}
    out = {}
    for a, b in BLOCKS:
        part = rounds[a - 1:b]
        paid = sum(p for _, w, p in part if w)
        c = sum(cust[str(sid)] for sid, w, _ in part if w)
        out[(a, b)] = (paid, c)
    buys = collections.defaultdict(list)
    cash = collections.defaultdict(lambda: 100000)
    storeless = {}
    for i, (sid, w, p) in enumerate(rounds, 1):
        if i in (11, 27, 34):
            storeless[i] = sum(1 for t in data["names"].values() if not buys[t] and cash[t] >= 50000)
        if w:
            buys[w].append(i); cash[w] -= p
    return out, buys, storeless


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("match", choices=sorted(MATCHES))
    ap.add_argument("--seeds", type=int, default=10)
    ap.add_argument("--seed", default="realfield-dev")
    ap.add_argument("--random-order", action="store_true")
    args = ap.parse_args()
    runs = []
    for i in range(args.seeds):
        data, by_team, rounds = play(args.match, f"{args.seed}/{args.match}/auction/{i}", args.random_order)
        runs.append((by_team, rounds))
    real_owner = data["owner"]
    real_cust = customers(real_owner, data["zones"], data["zs"], data["sz"])
    real_paid = collections.Counter()
    real_rounds = []
    for r in data["rounds"]:
        w = data["names"][r["WINNER_TEAM_ID"]] if r["WINNER_TEAM_ID"] else None
        bid = int(r["WINNING_BID"] or 0) if w else 0
        real_rounds.append((int(r["STORE_ID"]), w, bid))
        if w:
            real_paid[w] += bid
    real_blocks, real_buys, real_storeless = block_stats(real_rounds, data)
    sims = [block_stats(rounds, data) for _, rounds in runs]
    clones = dict(realfield.REAL_TEAMS[args.match])
    print(f"{args.match}: auction check, {args.seeds} auction(s) '{args.seed}', {'random' if args.random_order else 'real'} order of the stores")
    print("rk team           seat                 stores r/s   paid real -> sim (sd)        customers real -> sim (sd) | purchase rounds real -> sim mean (first, second)")
    for t in data["teams"]:
        team = t["team"]
        seat = clones.get(team) or (OURS[args.match].get(team, {}).get("name") or OURS[args.match].get(team, {}).get("strategy") or "idle")
        stores = [r[0][team]["stores"] for r in runs]
        paid = [r[0][team]["paid"] for r in runs]
        cust = [r[0][team]["customers"] for r in runs]
        errs = sum(r[0][team]["errors"] for r in runs)
        rs = sum(1 for o in real_owner.values() if o == team)
        firsts = [b[1][team][0] for b in sims if b[1][team]]
        seconds = [b[1][team][1] for b in sims if len(b[1][team]) > 1]
        rb = real_buys[team]
        print(f"{t['rank']:2d} {team[:14]:14s} {str(seat)[:20]:20s} {rs}/{st.fmean(stores):.1f}  {real_paid[team]:7,d} -> {st.fmean(paid):7,.0f} ({st.pstdev(paid):6,.0f})"
              f"   {real_cust[team]:4.0f} -> {st.fmean(cust):4.0f} ({st.pstdev(cust):3.0f}) |"
              f" {'R%02d' % rb[0] if rb else '  -'} {'R%02d' % rb[1] if len(rb) > 1 else '  -'} -> "
              f"{st.fmean(firsts) if firsts else 0:4.1f} {st.fmean(seconds) if seconds else 0:4.1f}" + (f"  !! {errs} errors" if errs else ""))
    print("by block of rounds: closing prices summed, real -> sim mean; customers per 1,000 credits, real -> sim mean")
    for blk in BLOCKS:
        rp, rc = real_blocks[blk]
        sp = st.fmean(b[0][blk][0] for b in sims)
        sc = st.fmean(b[0][blk][1] for b in sims)
        print(f"  rounds {blk[0]:2d}-{blk[1]:2d}: {rp:9,} -> {sp:9,.0f} ({sp / max(1, rp):.2f}) | customers per 1,000 credits {1000 * rc / max(1, rp):6.2f} -> {1000 * sc / max(1, sp):6.2f}")
    tp = sum(v[0] for v in real_blocks.values()); tc = sum(v[1] for v in real_blocks.values())
    sp = st.fmean(sum(v[0] for v in b[0].values()) for b in sims); sc = st.fmean(sum(v[1] for v in b[0].values()) for b in sims)
    print(f"  all rounds: {tp:9,} -> {sp:9,.0f} ({sp / max(1, tp):.2f}) | customers per 1,000 credits {1000 * tc / max(1, tp):6.2f} -> {1000 * sc / max(1, sp):6.2f}"
          f" | credits per customer {tp / max(1, tc):6.1f} -> {sp / max(1, sc):6.1f}")
    ours = set(OURS[args.match])
    rp, rc = clone_price(real_rounds, data, ours)
    sims_c = [clone_price(r, data, ours) for _, r in runs]
    sp, sc = st.fmean(x[0] for x in sims_c), st.fmean(x[1] for x in sims_c)
    print(f"  clones' stores only (our seats left out): credits per customer {rp / max(1, rc):6.1f} -> {sp / max(1, sc):6.1f}"
          f" (sim/real {sp / max(1, sc) / max(1e-9, rp / max(1, rc)):.3f})")

    def ci(values):
        half = 1.96 * st.stdev(values) / len(values) ** 0.5 if len(values) > 1 else 0.0
        return f"{st.fmean(values):.3f} +- {half:.3f}"

    real_all = tp / max(1, tc)
    real_late = real_blocks[BLOCKS[-1]][0] / max(1, real_blocks[BLOCKS[-1]][1])
    per_all = [sum(v[0] for v in b[0].values()) / max(1, sum(v[1] for v in b[0].values())) / real_all for b in sims]
    per_late = [b[0][BLOCKS[-1]][0] / max(1, b[0][BLOCKS[-1]][1]) / real_late for b in sims]
    per_sum = [b[0][BLOCKS[-1]][0] / max(1, real_blocks[BLOCKS[-1]][0]) for b in sims]
    per_clone = [x[0] / max(1, x[1]) / max(1e-9, rp / max(1, rc)) for x in sims_c]
    print(f"BIAS (per auction, mean +- 95%): credits per customer sim/real, all stores {ci(per_all)}; clones' stores {ci(per_clone)};"
          f" rounds 27-40 {ci(per_late)}; rounds 27-40 closing sum sim/real {ci(per_sum)}")
    print("teams without a store and with at least 50,000 at the start of rounds 11 / 27 / 34: real "
          + " / ".join(str(real_storeless[i]) for i in (11, 27, 34)) + " -> sim " + " / ".join(f"{st.fmean(b[2][i] for b in sims):.1f}" for i in (11, 27, 34)))
    # Round by round: the same winner as in the game, and the closing price off by how much.
    same = st.fmean(st.fmean(1.0 if r[i][1] == real_rounds[i][1] else 0.0 for i in range(len(real_rounds))) for _, r in runs)
    off = st.fmean(st.fmean(abs(r[i][2] - real_rounds[i][2]) for i in range(len(real_rounds))) for _, r in runs)
    print(f"round by round (real order only meaningful): same winner as in the game {same:.2f} of the rounds; closing price off by {off:,.0f} on average")
    rc = [w for _, w, _ in real_rounds]
    print(f"stores without a winner: {sum(1 for w in rc if not w)} -> {st.fmean(sum(1 for _, w, _ in r if not w) for _, r in runs):.1f}; "
          f"sold under 1,000: {sum(1 for _, w, p in real_rounds if w and p < 1000)} -> {st.fmean(sum(1 for _, w, p in r if w and p < 1000) for _, r in runs):.1f}")
    # Where the Dianas ended up: the round of their store of 0.7 of the best and up (None: none).
    q = store_quality(data)
    dianas = [t["team"] for t in data["teams"] if "diana" in str(clones.get(t["team"]) or "")]
    if dianas:
        def tops(rounds):
            return {t: next((i for i, (sid, w, _) in enumerate(rounds, 1) if w == t and q[str(sid)] >= 0.7), None) for t in dianas}
        real_tops = tops(real_rounds)
        sim_tops = [tops(r) for _, r in runs]
        got = [v for st_ in sim_tops for v in st_.values()]
        print("Dianas' top store (0.7 and up), round real -> sim: " + ", ".join(
            f"{t} R{real_tops[t] or 0:02d} -> {st.fmean(x[t] for x in sim_tops if x[t]) if any(x[t] for x in sim_tops) else 0:4.1f}" for t in dianas)
            + f"; share of Dianas with one: real {sum(1 for v in real_tops.values() if v) / len(dianas):.2f} -> sim {sum(1 for v in got if v) / len(got):.2f}"
            + f"; share of the auction when bought: real {st.fmean((v - 1) / len(real_rounds) for v in real_tops.values() if v):.2f} -> sim {st.fmean((v - 1) / len(real_rounds) for v in got if v):.2f}")
    top = [t["team"] for t in data["teams"][:4]]
    print("top four, customers real -> sim: " + ", ".join(f"{t} {real_cust[t]:.0f} -> {st.fmean(r[0][t]['customers'] for r in runs):.0f}" for t in top))


if __name__ == "__main__":
    main()
