"""Replay real auctions from match exports with one team replaced by one of our agents.

    .venv/bin/python experiments/auction_replay.py --export DIR [--export DIR ...] \
        --spec '{"kind":"spicebot","strategy":"enhanced_v2"}' [--spec ...] [--lag 0.45] [--arrive 0.12]

The exports of the teams' practice server hold every bid of every round with its timestamp. For
each export and each seat (each team that played), the team's own bids are taken out and an agent
built from an arena spec bids in its place, through the same :class:`Observation` the live bot
gets: at the opening of a round, and once at the "final call" with the high bid that was visible
``--lag`` seconds before the deadline. Its bid arrives ``--arrive`` seconds before the deadline:
it is refused if a rival bid at least as high is already in, and it wins if it is above every
recorded rival bid of the round, including the snipes that came after it looked.

What a replay cannot know is how rivals would have reacted. Two things keep it honest:

  * a rival that loses, in the replay, a store it won in reality keeps its cash and its slot and
    comes back as a hidden last-moment bidder with the same amount on every later store about as
    good (and pushes out, in turn, whoever would have won that one);
  * a recorded bid counts only if, in the replay, that rival still has a free slot and the cash.

It measures the auction only: stores, credits paid, and customers at equal ratings once every
store has its replayed owner. Not a simulator of the game that follows.
"""

from __future__ import annotations

import argparse
import collections
import csv
import json
import random
import statistics
import sys
from datetime import datetime
from itertools import pairwise
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from arena.core import base_settings, build_agent, game_params, merged_params  # noqa: E402

from spicebot.api.contract import PHASE_AUCTION  # noqa: E402
from spicebot.core.model import AuctionRules, RoundInfo  # noqa: E402
from spicebot.rules.engine import Store, Supplier, World, Zone  # noqa: E402
from spicebot.sim.adapter import observe  # noqa: E402

RULES = AuctionRules(100_000, 10, 250, 500, 2, 1, 1_000_000)
ALIKE = 0.85  # a displaced rival comes back for stores at least this good compared with the one it lost
#: One figure for an auction: customers less the cash paid, a customer counted as this many credits
#: (about 4,700 credits of profit a customer over 500 ticks, cash at the start worth 2-3 times its face).
CREDITS_PER_CUSTOMER = 2000.0
#: What a customer drawn at equal ratings brought over a game of 500 ticks, in credits of final
#: score: the practice matches ended near customers x 4,000 to 5,300 (E42, E50).
SCORE_PER_CUSTOMER = 4500.0
#: What a credit kept after the auction is worth at the start of the game, by the cash at hand
#: (the supply module's curve, docs/apex/supply.md: 6-9 at 5,000, 4 at 8,000, 2 at 15,000, face
#: value from 25,000 on), as (cash, worth of the next credit) points joined by straight lines.
CASH_WORTH = ((0, 9.0), (5_000, 7.5), (8_000, 4.0), (15_000, 2.0), (25_000, 1.0))


def cash_score(cash: float) -> float:
    """Final score that ``cash`` left after the auction stands for: the area under CASH_WORTH."""
    total, cash = 0.0, max(0.0, cash)
    for (c0, w0), (c1, w1) in pairwise(CASH_WORTH):
        if cash <= c0:
            return total
        top = min(cash, c1)
        w_top = w0 + (w1 - w0) * (top - c0) / (c1 - c0)
        total += (w0 + w_top) / 2 * (top - c0)
    return total + max(0.0, cash - CASH_WORTH[-1][0]) * CASH_WORTH[-1][1]


def score_estimate(customers: float, paid: float) -> float:
    """The final score an auction result points to: its customers and the cash it left."""
    return SCORE_PER_CUSTOMER * customers + cash_score(RULES.starting_balance - paid)


def _ts(text: str) -> float:
    return datetime.strptime(text if "." in text else text + ".000000", "%Y-%m-%d %H:%M:%S.%f").timestamp()


class Export:
    def __init__(self, path: str, drop: frozenset[str] = frozenset()) -> None:
        """``drop``: teams taken out of the record altogether, as if they had not played (our own
        other instances, when several of them sat in one match and bid one another up)."""
        self.path = Path(path)
        self.name = self.path.name
        teams = {r["ID"]: r["NAME"] for r in self._rows("db/teams.csv")}
        self.teams = [t for t in teams.values() if t not in drop]
        zone_stores: dict[int, list[int]] = collections.defaultdict(list)
        for r in self._rows("db/zone_stores.csv"):
            zone_stores[int(r["ZONE_ID"])].append(int(r["STORE_ID"]))
        self.zones = [(int(r["ID"]), r["NAME"], int(r["POPULATION"]), tuple(sorted(zone_stores[int(r["ID"])])))
                      for r in self._rows("db/zones.csv")]
        self.stores = [(int(r["ID"]), r["NAME"], int(r["SHELF_CAPACITY"])) for r in self._rows("db/stores.csv")]
        self.suppliers = [(int(r["ID"]), r["NAME"], int(r["PRICE_PER_UNIT"]), int(r["CAPACITY_PER_TICK"]))
                          for r in self._rows("db/suppliers.csv")]
        bids: dict[str, list[tuple[float, str, int]]] = collections.defaultdict(list)
        for b in self._rows("db/auction_bids.csv"):
            if teams[b["TEAM_ID"]] not in drop:
                bids[b["ROUND_ID"]].append((_ts(b["TIMESTAMP"]), teams[b["TEAM_ID"]], int(b["AMOUNT"])))
        self.rounds = []
        for r in sorted(self._rows("db/auction_rounds.csv"), key=lambda r: int(r["ID"])):
            winner, price = teams.get(r["WINNER_TEAM_ID"]), int(r["WINNING_BID"] or 0)
            if winner in drop:  # the store goes to the best bid of those who stay, if there was one
                price, winner = max(((amt, team) for _, team, amt in bids.get(r["ID"], [])), default=(0, None))
            self.rounds.append({
                "id": int(r["ID"]), "store": int(r["STORE_ID"]), "end": _ts(r["END_TIME"]),
                "bids": sorted(bids.get(r["ID"], [])), "winner": winner, "price": price,
            })
        self.zones_of = {sid: [z for z in self.zones if sid in z[3]] for sid, _, _ in self.stores}

    def _rows(self, name: str) -> list[dict[str, str]]:
        with (self.path / name).open(newline="", encoding="utf-8") as fh:
            return list(csv.DictReader(fh))

    def quality(self, sid: int) -> float:
        """Customers if every store of its zones had an owner: comparable before the auction ends."""
        return sum(z[2] / len(z[3]) for z in self.zones_of[sid])

    def customers(self, sid: int, owner: dict[int, str | None]) -> float:
        return sum(z[2] / max(1, sum(1 for s in z[3] if owner.get(s))) for z in self.zones_of[sid])

    def actual(self, team: str) -> tuple[int, int, float]:
        owner = {r["store"]: r["winner"] for r in self.rounds}
        mine = [r for r in self.rounds if r["winner"] == team]
        return len(mine), sum(r["price"] for r in mine), sum(self.customers(r["store"], owner) for r in mine)


def replay(ex: Export, seat: str, spec: dict[str, Any], strategy: dict[str, Any], *, lag: float, arrive: float,
           trace: bool = False, lobby: int = 0) -> dict[str, Any]:
    # Teams that sat in the lobby and never played: the live bot counts them (it keeps the largest
    # team count it has seen), so they are in the world too, with their cash and no bids.
    idle = [f"(lobby {i})" for i in range(1, max(0, lobby - len(ex.teams)) + 1)]
    world = World(
        game_params(merged_params({})),
        playing_ticks=500,
        zones=[Zone(i, n, p, s) for i, n, p, s in ex.zones],
        stores=[Store(i, n, c, None, 3.0) for i, n, c in ex.stores],
        suppliers=[Supplier(i, n, p, c) for i, n, p, c in ex.suppliers],
        balances=dict.fromkeys([*ex.teams, *idle], RULES.starting_balance),
    )
    agent = build_agent(spec, strategy, random.Random(f"{ex.name}/{seat}"))
    slots = dict.fromkeys(ex.teams, RULES.max_stores_per_team)
    zone_names = {sid: tuple(z[1] for z in ex.zones_of[sid]) for sid, _, _ in ex.stores}
    closing: list[int] = []
    closing_prices: dict[int, int] = {}
    auctioned: set[int] = set()
    displaced: list[tuple[str, int, float]] = []  # (team, amount, quality of the store it lost)
    log = []
    errors = 0

    def eligible(team: str, amount: int) -> bool:
        return slots[team] > 0 and world.balance[team] >= amount

    for n, rnd in enumerate(ex.rounds, 1):
        sid, end = rnd["store"], rnd["end"]
        rivals = [(t, team, amt) for t, team, amt in rnd["bids"] if team != seat and eligible(team, amt)]
        hidden = [(end, team, amt) for team, amt, q in displaced
                  if eligible(team, amt) and ex.quality(sid) >= ALIKE * q and team != seat]
        seen = [(amt, team) for t, team, amt in rivals if t <= end - lag]
        vis_amt, vis_team = max(seen, default=(0, None))

        def ask(high: int, leader: str | None, final: bool, sid: int = sid, n: int = n) -> int | None:
            nonlocal errors
            info = RoundInfo(n, world.stores[sid].name, sid, world.stores[sid].capacity, zone_names[sid], high, leader,
                             1_800_000_000_000 + n * 10_000)
            obs = observe(world, seat, auction=RULES, phase=PHASE_AUCTION, open_rounds=(info,), rounds_closed=len(auctioned),
                          auctioned_store_ids=auctioned, closing_bids=closing, closing_prices=closing_prices,
                          reveal_game_length=False)
            try:
                return agent.auction_bid(obs, info, final=final)
            except Exception:  # an agent that raises is silent for that call, as in the simulator
                errors += 1
                return None

        ours = 0
        plan: dict[str, Any] = {}
        if slots[seat] > 0:
            early = ask(0, None, False)
            if early is not None and RULES.min_bid <= early <= world.balance[seat]:
                ours = early
            high, leader = (ours, seat) if ours > vis_amt else (vis_amt, vis_team)
            late = ask(high, leader, True) if leader != seat else None
            plan = dict(getattr(agent, "last_plan", None) or {})  # the agent's own figures, if it keeps any
            if late is not None and late > high and late <= world.balance[seat]:
                in_already = max((amt for t, _, amt in rivals if t <= end - arrive), default=0)
                if late > in_already:  # otherwise the server answers BID_TOO_LOW
                    ours = late
        best_amt, best_team = max(((amt, team) for _, team, amt in rivals + hidden), default=(0, None))
        if ours > best_amt:
            winner, price = seat, ours
        else:
            winner, price = best_team, best_amt
        high_bid = max(ours, best_amt)
        if winner is not None:
            world.stores[sid].owner = winner
            world.balance[winner] -= price
            slots[winner] -= 1
            displaced = [d for d in displaced if d[0] != winner]
            # Whoever would have won without the newcomer (us, or a displaced rival) comes back later.
            real = max(((amt, team) for _, team, amt in rivals), default=(0, None))
            if real[1] is not None and real[1] != winner:
                displaced.append((real[1], real[0], ex.quality(sid)))
        closing.append(high_bid)
        if winner is not None:
            closing_prices[sid] = price
        auctioned.add(sid)
        if trace:
            log.append({"round": n, "store": world.stores[sid].name, "quality": round(ex.quality(sid)), "visible": vis_amt,
                        "ours": ours, "rival_final": best_amt, "winner": winner, "price": price, "plan": plan})
    owner = {sid: s.owner for sid, s in world.stores.items()}
    mine = [sid for sid, o in owner.items() if o == seat]
    return {
        "export": ex.name, "seat": seat, "stores": len(mine),
        "paid": RULES.starting_balance - world.balance[seat],
        "customers": sum(ex.customers(sid, owner) for sid in mine),
        "bought": [(world.stores[sid].name, closing_prices.get(sid), round(ex.customers(sid, owner))) for sid in mine],
        "errors": errors, "log": log,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--export", action="append", required=True)
    ap.add_argument("--spec", action="append", required=True, help="arena spec (JSON); repeatable")
    ap.add_argument("--lag", type=float, default=0.45, help="seconds before the deadline at which the agent looks")
    ap.add_argument("--arrive", type=float, default=0.12, help="seconds before the deadline at which its bid arrives")
    ap.add_argument("--seats", default="all", help="'all' or team names separated by ';'")
    ap.add_argument("--trace", help="print the rounds of this seat (team name)")
    ap.add_argument("--lobby", default="", help="teams the live bot counted in each export's lobby, in the order of "
                    "--export and separated by commas (0 or missing: the teams that played)")
    ap.add_argument("--verbose", action="store_true", help="with --trace: every round, not only those we bid in")
    ap.add_argument("--drop", default="", help="teams left out of every export's record, separated by ';' "
                    "(our own other instances; the chosen seat is never dropped)")
    ap.add_argument("--out")
    args = ap.parse_args()
    strategy = dict(base_settings().strategy)
    drop = frozenset(t for t in args.drop.split(";") if t)
    exports = [Export(p, drop) for p in args.export]
    counts = [int(c or 0) for c in args.lobby.split(",")] if args.lobby else []
    lobby = {ex.name: (counts[i] if i < len(counts) else 0) for i, ex in enumerate(exports)}
    results: dict[str, list[dict[str, Any]]] = {}
    for text in args.spec:
        spec = json.loads(text)
        label = spec.get("label") or spec.get("strategy") or spec.get("name") or spec.get("kind")
        if spec.get("set"):
            label += " " + ",".join(f"{k}={v}" for k, v in spec["set"].items())
        if spec.get("knobs"):
            label += " " + ",".join(f"{k}={v}" for k, v in spec["knobs"].items())
        rows = []
        for ex in exports:
            seats = ex.teams if args.seats == "all" else [s for s in args.seats.split(";") if s in ex.teams]
            for seat in seats:
                rows.append(replay(ex, seat, spec, strategy, lag=args.lag, arrive=args.arrive, trace=seat == args.trace,
                                   lobby=lobby[ex.name]))
        results[label] = rows
    actual = [ex.actual(seat) for ex in exports for seat in (ex.teams if args.seats == "all" else
                                                              [s for s in args.seats.split(";") if s in ex.teams])]
    print(f"{'varianta':44s} locuri  magazine  fara magazin  platit   clienti   clienti/1000cr   erori   net*     scor*   pe meci (clienti/platit)")
    print(f"{'(ce a facut in realitate echipa inlocuita)':44s} {len(actual):5d}  {statistics.fmean(a[0] for a in actual):7.2f}  "
          f"{sum(1 for a in actual if a[0] == 0):10d}  {statistics.fmean(a[1] for a in actual):7,.0f}  "
          f"{statistics.fmean(a[2] for a in actual):7.1f}  {'':11s}  {'':5s}   {'':6s}  "
          f"{statistics.fmean(score_estimate(a[2], a[1]) for a in actual):9,.0f}")
    for label, rows in results.items():
        paid = statistics.fmean(r["paid"] for r in rows)
        cust = statistics.fmean(r["customers"] for r in rows)
        per_game = "  ".join(
            f"{statistics.fmean(r['customers'] for r in rows if r['export'] == ex.name):4.0f}/"
            f"{statistics.fmean(r['paid'] for r in rows if r['export'] == ex.name) / 1000:2.0f}k"
            if any(r["export"] == ex.name for r in rows)
            else "   -    "  # none of the chosen seats played in this export
            for ex in exports
        )
        print(f"{label[:44]:44s} {len(rows):5d}  {statistics.fmean(r['stores'] for r in rows):7.2f}  "
              f"{sum(1 for r in rows if r['stores'] == 0):10d}  {paid:7,.0f}  {cust:7.1f}  {cust / max(1.0, paid / 1000):11.1f}"
              f"  {sum(r['errors'] for r in rows):5d}   {cust - paid / CREDITS_PER_CUSTOMER:6.1f}  "
              f"{statistics.fmean(score_estimate(r['customers'], r['paid']) for r in rows):9,.0f}   {per_game}")
        if args.trace:
            for r in rows:
                if r["seat"] == args.trace:
                    print(f"   {r['export'][16:22]} {r['seat']}: {r['bought']} platit {r['paid']:,}")
                    for line in r["log"]:
                        if line["ours"] or line["winner"] == r["seat"] or args.verbose:
                            print("      ", line)
    if args.out:
        Path(args.out).write_text(json.dumps(results, indent=1, default=str), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
