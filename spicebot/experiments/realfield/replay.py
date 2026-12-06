# ruff: noqa
"""Shop replay of a practice match: the real auction outcome, every clone in its real team's seat.

    PYTHONPATH=src python experiments/realfield/replay.py game13 [--seeds 3] [--seed realfield-dev] [--only "Diana 1"]

Each store goes to the team that won it on the server, each team starts with the cash it had left,
and the clones of src/spicebot/sim/opponents/realfield.py play the 500 ticks. The table compares
every clone with its real team: score at ticks 100/200/300/500, price and rating of its larger
store, units sold, net cost per unit sold, contract lengths by period, share cancelled, offer over
list. The auction itself is validated separately (experiments/realfield/auction_check.py).
"""
import argparse, collections, os, random, statistics as st, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, ROOT, os.path.join(ROOT, "src")]

import extract  # noqa: E402
from arena.core import base_settings, build_agent, game_params, make_map, merged_params  # noqa: E402
from spicebot.core.model import AuctionRules  # noqa: E402
from spicebot.rules.engine import Limits, World  # noqa: E402
from spicebot.runtime.state import beliefs_from  # noqa: E402
from spicebot.sim.adapter import apply, observe, shared_view  # noqa: E402
from spicebot.sim.opponents import realfield  # noqa: E402

MATCHES = {
    "game7": ("20261205-234255-game7-practice-fixed", "sunday40"),
    "game12": ("20261206-010602-game12-practice-fixed", "sunday40"),
    "game13": ("20261206-015024-game13-practice-base", "practice13"),
    "game17": ("20261206-023059-game17-practice-base", "practice17"),
    "game20": ("20261206-030035-game20-practice-base", "practice20"),
}
OURS = {"kind": "spicebot", "strategy": "adaptive"}
#: What played our seats in each match (the closest arena bot); ``OURS`` elsewhere.
OUR_SEATS = {
    "game7": {"Byte M3 Pro": {"kind": "spicebot", "strategy": "enhanced_v2"}},
    "game12": {"Byte M3 Pro": {"kind": "spicebot", "strategy": "enhanced_v2"},
               "Byte M3 Pro 2": {"kind": "spicebot", "strategy": "adaptive"}},
    "game13": {"Byte M3 Pro": {"kind": "opponent", "name": "gpt62_apex_v2"},
               "Byte M3 Pro 2": {"kind": "opponent", "name": "gpt62_blackout_v2"}},
    "game17": {"Byte M3 Pro": {"kind": "opponent", "name": "gemini_plan"}},  # battles/README.md
    "game20": {},
}
MARKS = extract.MARKS


def play(match, seed, specs_override=None, trace=None, until=40):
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
    cash0 = {t["team"]: t["cash0"] for t in data["teams"]}
    world = World(truth, playing_ticks=500, zones=zones, stores=stores, suppliers=suppliers, balances=cash0,
                  limits=Limits(sim.max_live_contracts, sim.max_total_contracts))
    for sid, owner in data["owner"].items():
        assert int(sid) in world.stores, f"store {sid} is not on map {map_name}"
        world.stores[int(sid)].owner = owner
    rounds = data["rounds"]
    closing_bids = [int(r["WINNING_BID"] or 0) for r in rounds]
    closing_prices = {int(r["STORE_ID"]): int(r["WINNING_BID"] or 0) for r in rounds}
    strategy = dict(settings.strategy)
    agents = {}
    for team in teams:
        name = (specs_override or {}).get(team, clones.get(team))
        spec = name if isinstance(name, dict) else ({"kind": "opponent", "name": name} if name else OUR_SEATS[match].get(team, OURS))
        agents[team] = build_agent(spec, strategy, random.Random(f"{seed}/agent/{team}"))
    rng = random.Random(f"{seed}/game")
    order = list(teams)
    score = {t: {} for t in teams}
    store_log = collections.defaultdict(dict)
    sold = collections.Counter(); errors = collections.Counter(); rejected = collections.Counter()
    cancelled = {}
    while not world.finished:
        view = shared_view(world, {})
        rng.shuffle(order)
        for team in order:
            obs = observe(world, team, auction=rules, beliefs=beliefs, reveal_game_length=True, classifications={},
                          shared=view, closing_bids=closing_bids, closing_prices=closing_prices)
            try:
                actions = list(agents[team].actions(obs))
            except Exception as exc:
                errors[team] += 1
                if errors[team] == 1:
                    print(f"!! {team}: {type(exc).__name__}: {exc}", file=sys.stderr)
                actions = []
            refused = apply(world, team, actions)
            rejected[team] += len(refused)
            if refused and rejected[team] - len(refused) < 3:
                print(f"!! {team} t{world.tick}: refused {refused[0][1]} ({refused[0][0]})", file=sys.stderr)
            if trace and trace == team and world.tick < until:
                mine = [c for c in world.contracts.values() if c.team == team and c.live]
                real_t = data["by_tick"][team].get(world.tick)
                print(f"t{world.tick:3d} cash {obs.balance:7d} (real {real_t[1] if real_t else '-'}) live {len(mine)} qty/tick {sum(c.qty for c in mine if c.status == 'ACTIVE')}+{sum(c.qty for c in mine if c.status != 'ACTIVE')}q | "
                      + " ".join(f"s{sid}: stock {o.stock} price {o.price}" for sid, o in obs.own.items()) + " | "
                      + " ".join(type(a).__name__[:3] + ":" + ",".join(str(getattr(a, f)) for f in ("contract_id", "supplier_id", "store_id", "qty", "price", "duration") if hasattr(a, f)) for a in actions)
                      + (f" REFUSED {len(refused)}" if refused else ""))
        prices = {sid: s.price for sid, s in world.stores.items()}
        report = world.step()
        tick = world.tick
        for c in world.contracts.values():
            if c.status == "CANCELLED" and c.id not in cancelled:
                cancelled[c.id] = tick - 1
        for sid, r in report.stores.items():
            s = world.stores[sid]
            if s.owner is None:
                continue
            sold[s.owner] += r.sold
            store_log[sid][tick] = (prices[sid] or 0, s.rating, r.sold, r.willing)
        for team in teams:
            score[team][tick] = world.score(team)
    out = {}
    for t in data["teams"]:
        team = t["team"]
        cs = [c for c in world.contracts.values() if c.team == team]
        lengths = {}
        for name, lo, hi in (("0-10", 0, 10), ("11-30", 11, 30), ("31-60", 31, 60), ("61-", 61, 10 ** 9)):
            ds = [c.duration for c in cs if lo <= c.submitted_tick <= hi]
            lengths[name] = st.median(ds) if ds else 0
        list_price = {s.id: s.price for s in world.suppliers.values()}
        prem = [c.price - list_price[c.supplier_id] for c in cs]
        final = world.score(team)
        spent = cash0[team] + world.revenue[team] - final
        paths = {}
        for s in t["stores"]:
            log = store_log[int(s["id"])]
            paths[s["id"]] = [log.get(min(m + 1, 500), (0, 0.0, 0, 0)) for m in MARKS]
        cust = sum(s["cust0"] for s in t["stores"])
        cheapest = min(list_price.values())
        act = [c for c in cs if c.start_tick is not None]
        units = {c.id: c.qty * max(0, min(cancelled.get(c.id, c.end_tick), c.end_tick) - c.start_tick) for c in act}
        total = sum(units.values()) or 1
        cheap = sum(units[c.id] for c in act if list_price[c.supplier_id] <= cheapest + 1) / total
        list_mean = sum(units[c.id] * list_price[c.supplier_id] for c in act) / total
        never = sum(1 for c in cs if c.start_tick is None)
        out[team] = dict(cheap=cheap, list=list_mean, never=never, ppct=(final - cash0[team]) / max(1.0, cust * 500), score=final, marks=tuple(score[team].get(m, 0) for m in (100, 200, 300, 500)), sold=sold[team],
                         cost=spent / max(1, sold[team]), n=len(cs), cancelled=sum(c.status == "CANCELLED" for c in cs) / max(1, len(cs)),
                         premium=st.fmean(prem) if prem else 0.0, lengths=lengths, paths=paths, errors=errors[team], rejected=rejected[team],
                         price=world.revenue[team] / max(1, sold[team]))
    return data, out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("match", choices=sorted(MATCHES))
    ap.add_argument("--seeds", type=int, default=3)
    ap.add_argument("--seed", default="realfield-dev")
    ap.add_argument("--only", default="")
    ap.add_argument("--paths", action="store_true", help="print the price and rating path of every store")
    ap.add_argument("--trace", default="", help="team whose first ticks are printed (cash, stock, actions)")
    ap.add_argument("--until", type=int, default=40)
    args = ap.parse_args()
    runs = []
    for i in range(args.seeds):
        data, out = play(args.match, f"{args.seed}/{args.match}/{i}", trace=args.trace or None, until=args.until)
        runs.append(out)
    clones = dict(realfield.REAL_TEAMS[args.match])
    mean = lambda f: st.fmean(f(r) for r in runs)
    print(f"{args.match}: shop replay with the real auction outcome, {args.seeds} seed(s) '{args.seed}'. real -> clone (clone/real)")
    print("rk team           clone               score real -> sim    ratio | @100 real/sim  @300 real/sim | sold k r/s | price r/s | cost r/s | n r/s | canc% r/s | prem r/s | D by period real / sim")
    ratios = []
    for t in data["teams"]:
        team = t["team"]
        if args.only and args.only not in team:
            continue
        s = t["supply"] or dict(n=0, cancelled=0, premium=0, lengths={k: (0, 0) for k in ("0-10", "11-30", "31-60", "61-")}, cost=0)
        sim_score = mean(lambda r: r[team]["score"])
        ratio = sim_score / max(1, t["score"])
        if clones.get(team):
            ratios.append((t["rank"], team, ratio))
        errs = sum(r[team]["errors"] + r[team]["rejected"] for r in runs)
        print(f"{t['rank']:2d} {team[:14]:14s} {str(clones.get(team) or 'adaptive (ours)')[:19]:19s} {t['score']:9,d} -> {sim_score:9,.0f}  {ratio:5.2f} |"
              f" {t['marks'][0] // 1000:4d}/{mean(lambda r: r[team]['marks'][0]) / 1000:4.0f}  {t['marks'][2] // 1000:5d}/{mean(lambda r: r[team]['marks'][2]) / 1000:5.0f} |"
              f" {t['sold'] / 1000:4.0f}/{mean(lambda r: r[team]['sold']) / 1000:4.0f} | {t['price']:.1f}/{mean(lambda r: r[team]['price']):.1f} | {s['cost']:.1f}/{mean(lambda r: r[team]['cost']):.1f} |"
              f" {s['n']:3d}/{mean(lambda r: r[team]['n']):3.0f} | {100 * s['cancelled']:2.0f}/{100 * mean(lambda r: r[team]['cancelled']):2.0f} | {s['premium']:.2f}/{mean(lambda r: r[team]['premium']):.2f} | "
              + " ".join(f"{s['lengths'][k][1]:g}" for k in s["lengths"]) + " / " + " ".join(f"{st.median(r[team]['lengths'][k] for r in runs):g}" for k in s["lengths"])
              + (f"  !! {errs} errors/rejected" if errs else ""))
        if args.paths or args.only:
            for sdata in t["stores"]:
                real = sdata["path"]
                simp = runs[0][team]["paths"][sdata["id"]]
                print(f"      s{sdata['id']} c0 {sdata['cust0']:.0f} price real " + " ".join(str(x[0]) if x[0] < 1000 else "X" for x in real))
                print(f"      {'':12s} price sim  " + " ".join(str(x[0]) if x[0] < 1000 else "X" for x in simp))
                print(f"      {'':12s} rating real " + " ".join(f"{x[1]:.1f}" for x in real) + " | sold real " + " ".join(str(x[2]) for x in real[::2]))
                print(f"      {'':12s} rating sim  " + " ".join(f"{x[1]:.1f}" for x in simp) + " | sold sim  " + " ".join(str(x[2]) for x in simp[::2]))
    print("\nper team: customers at equal ratings | paid at the auction | unit cost real/sim | mean price real/sim | profit per customer-tick real/sim | final score clone/real"
          " | units from list <= cheapest+1 real/sim | mean list price of units real/sim | never-activated contracts sim")
    for t in data["teams"]:
        team = t["team"]
        cust = sum(s["cust0"] for s in t["stores"])
        paid = sum(s["price"] for s in t["stores"])
        real_ppct = (t["score"] - t["cash0"]) / max(1.0, cust * 500)
        s = t["supply"] or dict(cost=0)
        print(f"  {t['rank']:2d} {team[:16]:16s} {cust:5.0f} {paid:7,d} | {s['cost']:5.2f} {mean(lambda r: r[team]['cost']):5.2f} | "
              f"{t['price']:4.1f} {mean(lambda r: r[team]['price']):4.1f} | {real_ppct:5.2f} {mean(lambda r: r[team]['ppct']):5.2f} | "
              f"{mean(lambda r: r[team]['score']) / max(1, t['score']):4.2f} | {100 * s.get('cheap', 0):3.0f}% {100 * mean(lambda r: r[team]['cheap']):3.0f}% |"
              f" {s.get('list', 0):5.2f} {mean(lambda r: r[team]['list']):5.2f} | {mean(lambda r: r[team]['never']):4.0f}")
    if ratios:
        top = [r for rank, _, r in ratios if rank <= 4]
        print(f"clone/real final score: top four {', '.join(f'{r:.2f}' for r in top)}; all clones median {st.median(r for _, _, r in ratios):.2f}, "
              f"mean abs log-residual {st.fmean(abs(__import__('math').log(max(r, 1e-9))) for _, _, r in ratios if r > 0):.3f}")


if __name__ == "__main__":
    main()
