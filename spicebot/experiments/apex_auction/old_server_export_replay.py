"""Replay of a real auction: what a bid rule would have bid, won and paid if rivals bid as recorded.

    .venv/bin/python -m arena.apex_auction_replay --spec '{"kind":"spicebot","strategy":"apex_predator"}'
    .venv/bin/python -m arena.apex_auction_replay --spec '{"kind":"spicebot","strategy":"enhanced_v3"}' --teams-seen 27 --rounds

The exports of the practice matches (``battles/*/server_export``) hold every accepted bid of the
auction with its timestamp. This tool puts a strategy in the seat our bot had, shows it each round
as the live bot would have seen it (owners, every team's cash, the bid in view at each server
poll) and asks it for its bids exactly as the runtime does: when the round opens, when the bid in
view changes, and once at the final call. Rivals' recorded bids are then replayed around ours under
the server's rules (strictly above the high bid, within cash, under the store cap, the leader may
not raise; the highest bid wins and pays itself).

What it is good for: comparing two rules on the same recorded auction. What it is NOT:

* a prediction. Once our seat wins a store somebody else won, or leaves one it had bought, that
  team's later bids are still the recorded ones, made with cash and slots it no longer has in the
  replayed world (a recorded bid it can no longer make is dropped; bids it would have made instead
  are unknown);
* rivals never answer us. A bid of ours that is in view before the last poll could have been
  answered (rounds marked ``early``); the final call is assumed to land after the last poll;
* the bid in view at our final call is the one of the poll named by ``--final-sees`` (default: two
  polls before the deadline, which is what the live bot had in the practice matches; the
  simulator shows its bots one poll more);
* three recordings of two matches on one map with one set of rivals.
"""

from __future__ import annotations

import argparse
import csv
import dataclasses
import datetime as dt
import json
import random
import sys
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from arena.core import PROJECT, base_settings, build_agent
from spicebot.api.contract import PHASE_AUCTION
from spicebot.core.model import (
    Agent,
    AuctionRules,
    Observation,
    OwnStore,
    RoundInfo,
    Standing,
    StoreInfo,
    SupplierInfo,
    ZoneInfo,
)
from spicebot.runtime.state import beliefs_from

BATTLES = PROJECT / "battles"


@dataclass(frozen=True, slots=True)
class Bid:
    at_s: float  # seconds since the round opened
    team: str
    amount: int


@dataclass(frozen=True, slots=True)
class Round:
    round_id: int
    store_id: int
    bids: tuple[Bid, ...]
    winner: str | None
    price: int


@dataclass(frozen=True, slots=True)
class Export:
    name: str
    game: dict[str, Any]
    teams: tuple[str, ...]
    zones: dict[int, tuple[str, int, tuple[int, ...]]]  # id -> (name, population, store ids)
    stores: dict[int, tuple[str, int]]  # id -> (name, shelf capacity)
    suppliers: dict[int, tuple[str, int, int]]  # id -> (name, price, capacity)
    rounds: tuple[Round, ...]

    def zones_of(self, store_id: int) -> tuple[int, ...]:
        return tuple(sorted(z for z, (_, _, members) in self.zones.items() if store_id in members))


def _stamp(text: str) -> dt.datetime:
    head, _, frac = text.strip().partition(".")
    return dt.datetime.strptime(f"{head}.{(frac + '000000')[:6]}", "%Y-%m-%d %H:%M:%S.%f")


def _rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def load_export(directory: Path) -> Export:
    """A match export (the folder that holds ``auction_bids.csv``)."""
    game = json.loads((directory / "game.json").read_text(encoding="utf-8"))["status"]
    team_name = {int(r["ID"]): r["NAME"] for r in _rows(directory / "teams.csv")}
    members: dict[int, list[int]] = {}
    for r in _rows(directory / "zone_stores.csv"):
        members.setdefault(int(r["ZONE_ID"]), []).append(int(r["STORE_ID"]))
    zones = {
        int(r["ID"]): (r["NAME"], int(r["POPULATION"]), tuple(sorted(members.get(int(r["ID"]), ()))))
        for r in _rows(directory / "zones.csv")
    }
    stores = {int(r["ID"]): (r["NAME"], int(r["SHELF_CAPACITY"])) for r in _rows(directory / "stores.csv")}
    suppliers = {
        int(r["ID"]): (r["NAME"], int(r["PRICE_PER_UNIT"]), int(r["CAPACITY_PER_TICK"]))
        for r in _rows(directory / "suppliers.csv")
    }
    by_round: dict[int, list[tuple[dt.datetime, int, str, int]]] = {}
    for r in _rows(directory / "auction_bids.csv"):
        by_round.setdefault(int(r["ROUND_ID"]), []).append(
            (_stamp(r["TIMESTAMP"]), int(r["ID"]), team_name[int(r["TEAM_ID"])], int(r["AMOUNT"]))
        )
    rounds = []
    for r in sorted(_rows(directory / "auction_rounds.csv"), key=lambda r: int(r["ID"])):
        start = _stamp(r["START_TIME"])
        bids = tuple(
            Bid((at - start).total_seconds(), team, amount)
            for at, _, team, amount in sorted(by_round.get(int(r["ID"]), ()))
        )
        winner = team_name[int(r["WINNER_TEAM_ID"])] if r["WINNER_TEAM_ID"] else None
        rounds.append(Round(int(r["ID"]), int(r["STORE_ID"]), bids, winner, int(r["WINNING_BID"] or 0)))
    participants = tuple(t["name"] for t in game.get("participatingTeams", ())) or tuple(team_name.values())
    return Export(directory.parent.name, game, participants, zones, stores, suppliers, tuple(rounds))


def default_seat(export: Export) -> str:
    """Our team in that match: the battle folder is named ``<date>-<time>-<strategy>-<Team_Name>``."""
    guess = export.name.split("-", 3)[-1].replace("_", " ")
    if guess in export.teams:
        return guess
    raise SystemExit(f"{export.name}: nu găsesc echipa noastră ({guess!r}); folosește --seat")


def found_exports() -> list[Path]:
    return sorted(p.parent for p in BATTLES.glob("*/server_export/auction_bids.csv"))


# --------------------------------------------------------------------------- the replayed world


@dataclass(slots=True)
class RoundLog:
    index: int
    store_id: int
    zones: tuple[int, ...]
    seen: int  # the bid in view at our final call
    seen_leader: str | None
    ours: int | None  # our bid at the final call
    early: list[int]  # our bids before the final call (rivals could have answered them)
    rival_top: int  # the highest rival bid that stood in the replayed world
    rival_top_team: str | None
    winner: str | None
    price: int
    recorded_winner: str | None
    recorded_price: int
    dropped: int  # recorded rival bids that were no longer possible in the replayed world
    decision_ms: float = 0.0


@dataclass(slots=True)
class Replay:
    export: str
    seat: str
    spec: dict[str, Any]
    rounds: list[RoundLog] = field(default_factory=list)
    stores: list[int] = field(default_factory=list)
    paid: int = 0
    customers: float = 0.0
    recorded_stores: list[int] = field(default_factory=list)
    recorded_paid: int = 0
    recorded_customers: float = 0.0
    best_pair: tuple[float, int, tuple[int, ...]] = (0.0, 0, ())
    errors: int = 0
    worst_ms: float = 0.0


class _World:
    def __init__(self, export: Export, seat: str, rules: AuctionRules, teams_seen: int | None) -> None:
        self.export, self.seat, self.rules = export, seat, rules
        self.cash = dict.fromkeys(export.teams, rules.starting_balance)
        self.owner: dict[int, str | None] = dict.fromkeys(export.stores)
        self.closed: list[tuple[int, int]] = []  # (store id, highest bid) in closing order
        self.team_count = teams_seen or len(export.teams)
        settings = base_settings()
        self.params = beliefs_from(settings.overrides, settings.priors)
        self.zone_ids = {sid: export.zones_of(sid) for sid in export.stores}

    def owned(self, team: str) -> int:
        return sum(1 for o in self.owner.values() if o == team)

    def observation(self, open_round: RoundInfo | None) -> Observation:
        ex = self.export
        stores = {
            sid: StoreInfo(sid, name, capacity, self.zone_ids[sid], self.owner[sid], 3.0)
            for sid, (name, capacity) in ex.stores.items()
        }
        zones = {zid: ZoneInfo(zid, name, pop, members, True) for zid, (name, pop, members) in ex.zones.items()}
        suppliers = {i: SupplierInfo(i, name, price, cap, 0) for i, (name, price, cap) in ex.suppliers.items()}
        standings = tuple(
            sorted((Standing(t, c, c, 0, None) for t, c in self.cash.items()), key=lambda s: -s.score)
        )
        own = {sid: OwnStore(sid, 0, None, ex.stores[sid][1]) for sid, o in self.owner.items() if o == self.seat}
        return Observation(
            me=self.seat,
            phase=PHASE_AUCTION,
            tick=0,
            balance=self.cash[self.seat],
            auction=self.rules,
            team_count=self.team_count,
            stores=stores,
            zones=zones,
            suppliers=suppliers,
            own=own,
            contracts=(),
            standings=standings,
            params=self.params,
            max_contract_duration=None,
            playing_ticks=None,
            playing_ticks_exact=False,
            open_rounds=() if open_round is None else (open_round,),
            rounds_closed=len(self.closed),
            auctioned_store_ids=frozenset(sid for sid, _ in self.closed),
            closing_bids=tuple(high for _, high in self.closed),
            closing_prices=dict(self.closed),
        )

    def customers(self, team: str) -> float:
        """Customers of a team at equal ratings: each zone split among its stores that have an owner."""
        total = 0.0
        for _, pop, members in self.export.zones.values():
            sold = [sid for sid in members if self.owner[sid] is not None]
            total += sum(pop / len(sold) for sid in sold if self.owner[sid] == team)
        return total


def _accept(world: _World, high: int, leader: str | None, bid: Bid) -> bool:
    """The server's test of a bid (AuctionService.placeBid)."""
    rules = world.rules
    return (
        rules.min_bid <= bid.amount <= rules.max_bid
        and bid.amount > high
        and bid.team != leader
        and world.owned(bid.team) < rules.max_stores_per_team
        and world.cash[bid.team] >= bid.amount
    )

#: Tolerance when comparing times in seconds.
_EPS = 1e-9


class _Table:
    """One round being replayed: the recorded rival bids around ours, under the server's rules."""

    def __init__(self, world: _World, seat: str, rivals: Sequence[Bid]) -> None:
        self.world, self.seat = world, seat
        self.pending = list(rivals)
        self.high = 0
        self.leader: str | None = None
        self.accepted: list[Bid] = []
        self.dropped = 0
        self.round_id = self.store_id = self.capacity = self.ends_at = 0
        self.store_name = ""
        self.zone_names: tuple[str, ...] = ()

    def advance(self, until: float) -> None:
        """Apply the recorded rival bids up to ``until`` seconds into the round."""
        while self.pending and self.pending[0].at_s <= until:
            bid = self.pending.pop(0)
            if _accept(self.world, self.high, self.leader, bid):
                self.high, self.leader = bid.amount, bid.team
                self.accepted.append(bid)
            else:
                self.dropped += 1

    def place(self, bid: Bid) -> None:
        self.advance(bid.at_s)
        if _accept(self.world, self.high, self.leader, bid):
            self.high, self.leader = bid.amount, bid.team
            self.accepted.append(bid)


def _ask(agent: Agent, table: _Table, info: RoundInfo, at: float, final: bool, log: RoundLog, out: Replay) -> None:
    """One call of the strategy, as the runtime makes it, and its bid placed at ``at`` seconds."""
    obs = table.world.observation(info)
    started = time.perf_counter()
    try:
        amount = agent.auction_bid(obs, info, final=final)
    except Exception:
        out.errors += 1
        amount = None
    took = (time.perf_counter() - started) * 1000.0
    log.decision_ms = max(log.decision_ms, took)
    out.worst_ms = max(out.worst_ms, took)
    if final:
        log.seen, log.seen_leader, log.ours = info.high_bid, info.leader, amount
    elif amount is not None:
        log.early.append(amount)
    if amount is not None:
        table.place(Bid(at, table.seat, int(amount)))


def replay(
    export: Export,
    spec: dict[str, Any],
    *,
    seat: str | None = None,
    final_sees_s: float | None = None,
    early_until_s: float | None = None,
    final_lands_s: float | None = None,
    teams_seen: int | None = None,
) -> Replay:
    """Play ``spec`` in ``seat`` through the recorded auction (see the module text for its limits).

    ``final_sees_s``: the server poll whose state our final call sees (seconds into the round);
    ``early_until_s``: the last poll at which the runtime still asks for an early bid;
    ``teams_seen``: the team count shown to the strategy when it differs from the participants
    (the live bot counted the lobby: 24 and 27 in the practice matches, where 20 played).
    """
    game = export.game
    duration = float(game["auctionRoundDurationSeconds"])
    poll = float(game["auctionPollIntervalMs"]) / 1000.0
    rules = AuctionRules(
        int(game["startingBalance"]),
        int(duration),
        int(game["auctionPollIntervalMs"]),
        int(game["auctionBidCooldownMs"]),
        int(game["auctionMaxStoresPerTeam"]),
        int(game["auctionMinBid"]),
        int(game["auctionMaxBid"]),
    )
    seat = seat or default_seat(export)
    sees = duration - 2 * poll if final_sees_s is None else final_sees_s
    early_until = duration - 4 * poll if early_until_s is None else early_until_s
    lands = duration - poll + 0.02 if final_lands_s is None else final_lands_s
    agent: Agent = build_agent(spec, dict(base_settings().strategy), random.Random(f"replay/{export.name}"))
    world = _World(export, seat, rules, teams_seen)
    recorded = _World(export, seat, rules, None)
    out = Replay(export.name, seat, spec)
    to_beat: dict[int, int] = {}
    ends_at = 1_800_000_000_000

    for index, rnd in enumerate(export.rounds, 1):
        store_name, capacity = export.stores[rnd.store_id]
        zone_names = tuple(sorted(export.zones[z][0] for z in world.zone_ids[rnd.store_id]))
        ends_at += int(duration * 1000)
        rivals = [b for b in rnd.bids if b.team != seat]
        log = RoundLog(index, rnd.store_id, world.zone_ids[rnd.store_id], 0, None, None, [], 0, None, None, 0,
                       rnd.winner, rnd.price, 0)
        table = _Table(world, seat, rivals)

        def info(shown: tuple[int, str | None], table: _Table = table) -> RoundInfo:
            return RoundInfo(table.round_id, table.store_name, table.store_id, table.capacity, table.zone_names,
                             shown[0], shown[1], table.ends_at)

        table.round_id, table.store_id, table.store_name = rnd.round_id, rnd.store_id, store_name
        table.capacity, table.zone_names, table.ends_at = capacity, zone_names, ends_at
        # The runtime asks when the round opens, when the bid in view changes (until the cooldown
        # of an early bid would block the decisive one) and once at the final call.
        shown: tuple[int, str | None] = (0, None)
        _ask(agent, table, info(shown), 0.05, False, log, out)
        for k in range(1, round(duration / poll)):
            at = k * poll
            if at > sees + _EPS:
                break
            table.advance(at)
            if (table.high, table.leader) != shown:
                shown = (table.high, table.leader)
                if at <= early_until + _EPS and table.leader != seat:
                    _ask(agent, table, info(shown), at + 0.1, False, log, out)
        _ask(agent, table, info(shown), lands, True, log, out)
        table.advance(duration)
        accepted, high, leader = table.accepted, table.high, table.leader
        log.dropped = table.dropped

        rival_bids = [b for b in accepted if b.team != seat]
        if rival_bids:
            top = max(rival_bids, key=lambda b: (b.amount, -b.at_s))
            log.rival_top, log.rival_top_team = top.amount, top.team
        if leader is not None:
            world.cash[leader] -= high
            world.owner[rnd.store_id] = leader
        world.closed.append((rnd.store_id, high))
        log.winner, log.price = leader, high
        # What it takes to win this store against the recorded rivals, for the hindsight optimum.
        recorded_rivals = [b.amount for b in rivals]
        to_beat[rnd.store_id] = max(recorded_rivals, default=0)
        if rnd.winner is not None:
            recorded.cash[rnd.winner] -= rnd.price
            recorded.owner[rnd.store_id] = rnd.winner
        if hasattr(agent, "actions"):
            try:
                agent.actions(world.observation(None))
            except Exception:
                out.errors += 1
        out.rounds.append(log)

    out.stores = sorted(sid for sid, o in world.owner.items() if o == seat)
    out.paid = rules.starting_balance - world.cash[seat]
    out.customers = world.customers(seat)
    out.recorded_stores = sorted(sid for sid, o in recorded.owner.items() if o == seat)
    out.recorded_paid = rules.starting_balance - recorded.cash[seat]
    out.recorded_customers = recorded.customers(seat)
    out.best_pair = hindsight(export, recorded, seat, to_beat, rules)
    return out


def hindsight(
    export: Export, recorded: _World, seat: str, to_beat: dict[int, int], rules: AuctionRules
) -> tuple[float, int, tuple[int, ...]]:
    """(customers, paid, stores) of the best stores the budget could have bought at one credit over
    every recorded rival bid, with the other stores owned as recorded. An upper mark, not a forecast:
    the teams that lose those stores would have bought others."""
    ids = sorted(export.stores)
    best: tuple[float, int, tuple[int, ...]] = (0.0, 0, ())
    cap = rules.max_stores_per_team

    def value(mine: tuple[int, ...]) -> float:
        total = 0.0
        for _, pop, members in export.zones.values():
            # A store our seat bought in the record and leaves here goes to the next bidder, if any.
            sold = [
                sid for sid in members
                if sid in mine
                or (recorded.owner[sid] is not None and (recorded.owner[sid] != seat or to_beat[sid] > 0))
            ]
            total += sum(pop / len(sold) for sid in sold if sid in mine)
        return total

    def search(start: int, mine: tuple[int, ...], paid: int) -> None:
        nonlocal best
        if mine:
            cand = (value(mine), paid, mine)
            if (cand[0], -cand[1]) > (best[0], -best[1]):
                best = cand
        if len(mine) >= cap:
            return
        for i in range(start, len(ids)):
            cost = to_beat[ids[i]] + 1
            if paid + cost <= rules.starting_balance:
                search(i + 1, (*mine, ids[i]), paid + cost)

    search(0, (), 0)
    return best


# --------------------------------------------------------------------------- output


def render(rep: Replay, export: Export, *, rounds: bool) -> str:
    lines = [f"{rep.export}  seat {rep.seat!r}  spec {json.dumps(rep.spec, ensure_ascii=False)}"]
    if rounds:
        lines.append(f"  {'#':>2} {'store':>5} {'zones':9} {'cust':>4} {'in view':>8} {'our bid':>8} {'rival top':>9} "
                     f"{'':16} {'result':>22}   recorded")
        for r in rep.rounds:
            naive = sum(export.zones[z][1] / len(export.zones[z][2]) for z in r.zones)
            ours = "-" if r.ours is None else str(r.ours)
            early = f" early {r.early}" if r.early else ""
            result = "nobody" if r.winner is None else f"{'WON' if r.winner == rep.seat else r.winner[:14]} {r.price}"
            rec = "nobody" if r.recorded_winner is None else f"{r.recorded_winner[:14]} {r.recorded_price}"
            dropped = f" ({r.dropped} recorded bids impossible)" if r.dropped else ""
            lines.append(f"  {r.index:2d} {r.store_id:5d} {list(r.zones)!s:9} {naive:4.0f} {r.seen:8d} {ours:>8} "
                         f"{r.rival_top:9d} {(r.rival_top_team or '')[:16]:16} {result:>22}   {rec}{early}{dropped}")
    best = rep.best_pair
    lines.append(f"  replayed: stores {rep.stores} paid {rep.paid} customers {rep.customers:.0f}"
                 f"   | recorded: stores {rep.recorded_stores} paid {rep.recorded_paid} customers {rep.recorded_customers:.0f}"
                 f"   | hindsight best: stores {list(best[2])} paid {best[1]} customers {best[0]:.0f}"
                 f"   | errors {rep.errors}, slowest decision {rep.worst_ms:.1f} ms")
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Reluarea licitațiilor reale cu o regulă de ofertare")
    ap.add_argument("--spec", action="append", required=True, help="strategia, ca spec de arenă (JSON); repetabil")
    ap.add_argument("--battle", action="append", help="folderul unei rulări din battles/ (implicit: toate cele cu export)")
    ap.add_argument("--seat", help="echipa în locul căreia joacă regula (implicit: botul nostru din acel meci)")
    ap.add_argument("--final-sees", type=float, default=None,
                    help="secunda sondajului a cărui stare o vede apelul final (implicit: durata rundei minus două sondaje)")
    ap.add_argument("--teams-seen", type=int, default=None,
                    help="numărul de echipe arătat strategiei (botul real a numărat lobby-ul: 24 și 27)")
    ap.add_argument("--rounds", action="store_true", help="arată fiecare rundă")
    ap.add_argument("--json", help="scrie rezultatele într-un fișier JSON")
    args = ap.parse_args(argv)
    folders = [Path(b) for b in args.battle] if args.battle else found_exports()
    results = []
    for folder in folders:
        directory = folder / "server_export" if (folder / "server_export").is_dir() else folder
        export = load_export(directory)
        for raw in args.spec:
            rep = replay(export, json.loads(raw), seat=args.seat, final_sees_s=args.final_sees, teams_seen=args.teams_seen)
            print(render(rep, export, rounds=args.rounds), flush=True)
            results.append({
                "export": rep.export, "seat": rep.seat, "spec": rep.spec, "stores": rep.stores, "paid": rep.paid,
                "customers": rep.customers, "recorded": [rep.recorded_stores, rep.recorded_paid, rep.recorded_customers],
                "hindsight": list(rep.best_pair), "errors": rep.errors,
                "rounds": [dataclasses.asdict(r) for r in rep.rounds],
            })
    if args.json:
        Path(args.json).write_text(json.dumps(results, ensure_ascii=False, default=str), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
