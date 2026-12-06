"""Replay the playing phase of a recorded practice match, with one team's shop run by one of our agents.

    .venv/bin/python experiments/game_replay.py --export battles/exports/<match> [--export ...]
        (no --spec: check that the replay reproduces the server, tick by tick and at the end)
    .venv/bin/python experiments/game_replay.py --export ... --seats "Byte M3 Pro;Stefan 1" \
        --spec '{"kind":"spicebot","strategy":"enhanced_v2"}' --spec '{"kind":"spicebot","strategy":"4:44_comeback"}'

An export of the teams' practice server holds every committed action of every team: the awards of
the auction, every contract submitted and cancelled (the server's log, in the order they took the
game lock) and every price change (db/price_changes.csv). Fed to our rules engine in that order
they give the recorded game back; the first form of the command checks that, against the server's
own totals of every tick and its final standings.

The second form takes the recorded actions of one team (a seat) out and lets an agent built from
an arena spec run that team's stores instead, through the same :class:`Observation` the live bot
gets, once a tick. The seat keeps the stores it won and the cash the auction left it, so what is
measured is the shop: supply, prices and rating, against what the real rivals did.

What a replay cannot know is how rivals would have reacted to us. Their prices and their orders
are the recorded ones; what they sell, which of their contracts get capacity and how their ratings
move is worked out by the engine, so they do lose customers to a better shop and capacity to an
earlier order. ``--when`` places our actions before or after the rivals' of the same tick, the two
ends of what the order at the supplier queues can do.

Not a simulator of the auction: for that, experiments/auction_replay.py.
"""

from __future__ import annotations

import argparse
import collections
import csv
import json
import random
import statistics
import sys
import zipfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from arena import xray  # noqa: E402
from arena.core import base_settings, build_agent, game_params, merged_params  # noqa: E402

from spicebot.api.contract import PHASE_PLAYING  # noqa: E402
from spicebot.core.model import AuctionRules  # noqa: E402
from spicebot.rules.engine import RuleViolation, Store, Supplier, World, Zone  # noqa: E402
from spicebot.sim.adapter import apply, observe  # noqa: E402

#: Kinds of log lines the replay uses, with the X-ray's own patterns for them.
_KINDS = (("tick", xray._TICK), ("submit", xray._SUBMIT), ("cancel", xray._CANCEL), ("award", xray._AWARD))


class Recorded:
    """One export: its tables, and the game's committed actions in the order the server took them."""

    def __init__(self, folder: str) -> None:
        self.path = Path(folder)
        self.name = self.path.name
        status = json.loads((self.path / "game.json").read_text(encoding="utf-8"))["status"]
        self.game_id = int(status["gameId"])
        self.ticks = int(status["playingTicks"])
        self.start_cash = int(status["startingBalance"])
        self.params = game_params(merged_params(status))
        self.rules = AuctionRules(
            self.start_cash, int(status["auctionRoundDurationSeconds"]), int(status["auctionPollIntervalMs"]),
            int(status["auctionBidCooldownMs"]), int(status["auctionMaxStoresPerTeam"]), int(status["auctionMinBid"]),
            int(status["auctionMaxBid"]),
        )
        self.team_names = {int(r["ID"]): r["NAME"] for r in self._rows("db/teams.csv")}
        self.teams = list(self.team_names.values())
        members: dict[int, list[int]] = collections.defaultdict(list)
        for r in self._rows("db/zone_stores.csv"):
            members[int(r["ZONE_ID"])].append(int(r["STORE_ID"]))
        self.zones = [(int(r["ID"]), r["NAME"], int(r["POPULATION"]), tuple(sorted(members[int(r["ID"])])))
                      for r in self._rows("db/zones.csv")]
        self.stores = [(int(r["ID"]), r["NAME"], int(r["SHELF_CAPACITY"])) for r in self._rows("db/stores.csv")]
        self.suppliers = [(int(r["ID"]), r["NAME"], int(r["PRICE_PER_UNIT"]), int(r["CAPACITY_PER_TICK"]))
                          for r in self._rows("db/suppliers.csv")]
        results = json.loads((self.path / "results.json").read_text(encoding="utf-8"))
        self.standings = {r["teamName"]: r for r in results["standings"]}
        #: auction round -> store, from the table (the log's slice may start after a round opened)
        self.round_store = {int(r["ID"]): int(r["STORE_ID"]) for r in self._rows("db/auction_rounds.csv")}
        prices: dict[int, list[tuple[int, int]]] = collections.defaultdict(list)
        for r in sorted(self._rows("db/price_changes.csv"), key=lambda r: int(r["ID"])):
            prices[int(r["TICK"])].append((int(r["STORE_ID"]), int(r["PRICE"])))
        self.events = self._events(prices)

    def _rows(self, name: str) -> list[dict[str, str]]:
        with (self.path / name).open(newline="", encoding="utf-8") as fh:
            return list(csv.DictReader(fh))

    def _log_lines(self) -> list[str]:
        """The server's log: kept in the zip next to the folder (it is 4 MB a game), or beside the tables."""
        loose = self.path / "server.log"
        if loose.exists():
            return loose.read_text(encoding="utf-8", errors="replace").splitlines()
        archive = self.path.with_name(self.name + ".zip")
        with zipfile.ZipFile(archive) as zf:
            return zf.read(f"{self.name}/server.log").decode("utf-8", errors="replace").splitlines()

    def _events(self, prices: dict[int, list[tuple[int, int]]]) -> list[tuple[str, str, tuple[Any, ...]]]:
        """(kind, team, data) in the server's order. The practice server does not log price changes,
        so those come from the table: a price set while tick ``t`` was current is in force when
        tick ``t + 1`` is played, and is placed right after tick ``t``'s line."""
        out: list[tuple[str, str, tuple[Any, ...]]] = []
        seen_tick = False
        for raw in self._log_lines():
            m = xray._LINE.match(raw)
            if m is None or m.group(5) != str(self.game_id):
                continue
            team, msg = m.group(7), m.group(11)
            if xray._PLAYING.match(msg):
                out.append(("playing", team, ()))
                continue
            for kind, rx in _KINDS:
                x = rx.match(msg)
                if x is None:
                    continue
                data = tuple(int(v) if v.isdigit() else v for v in x.groups())
                if kind == "tick":
                    if not seen_tick:  # everything priced before the first tick, the auction included
                        out += [("price", "", change) for change in prices.get(0, ())]
                        seen_tick = True
                    out.append((kind, team, data))
                    out += [("price", "", change) for change in prices.get(int(data[0]), ())]
                else:
                    out.append((kind, team, data))
                break
        return out


def replay(rec: Recorded, seat: str | None = None, spec: dict[str, Any] | None = None, *, when: str = "last",
           strategy: dict[str, Any] | None = None, exact_length: bool = False) -> dict[str, Any]:
    world = World(
        rec.params,
        playing_ticks=rec.ticks,
        zones=[Zone(i, n, p, s) for i, n, p, s in rec.zones],
        stores=[Store(i, n, c, None, rec.params.initial_rating) for i, n, c in rec.stores],
        suppliers=[Supplier(i, n, p, c) for i, n, p, c in rec.suppliers],
        balances=dict.fromkeys(rec.teams, rec.start_cash),
    )
    agent = None
    if seat is not None and spec is not None:
        agent = build_agent(spec, strategy or dict(base_settings().strategy), random.Random(f"{rec.name}/{seat}"))
    contract_ids: dict[int, int] = {}
    mismatches: list[str] = []
    checked = 0
    rejected = errors = 0
    playing = False
    series: dict[str, list[float]] = collections.defaultdict(list)

    def act() -> None:
        nonlocal rejected, errors
        if agent is None or seat is None or world.finished:
            return
        # The live bot reads only the contract-length limit, which leaves ten game lengths possible;
        # ``exact_length`` is the case in which the organizers have announced the length.
        obs = observe(world, seat, auction=rec.rules, phase=PHASE_PLAYING, reveal_game_length=exact_length)
        try:
            actions = list(agent.actions(obs))
        except Exception:  # an agent that raises does nothing that tick, as in the simulator
            errors += 1
            return
        rejected += len(apply(world, seat, actions))

    for kind, team, data in rec.events:
        if kind == "award":
            rid, team_id, amount, _outcome = data
            winner, sid = rec.team_names.get(int(team_id)), rec.round_store.get(int(rid))
            if winner is None or sid not in world.stores:
                mismatches.append(f"award of round {rid} could not be placed")
                continue
            world.stores[sid].owner = winner
            world.balance[winner] -= int(amount)
        elif kind == "playing":
            playing = True
            if when == "first":
                act()
        elif kind == "price":
            sid, price = data
            store = world.stores.get(int(sid))
            if store is not None and (agent is None or store.owner != seat):
                store.price = int(price)
        elif kind == "submit":
            if agent is not None and team == seat:
                continue
            cid, sid, sup, qty, price, dur = data
            try:
                contract_ids[int(cid)] = world.submit_contract(team, int(sup), int(sid), int(qty), int(price), int(dur)).id
            except (RuleViolation, KeyError) as exc:
                mismatches.append(f"tick {world.tick}: contract {cid} of {team} rejected: {exc}")
        elif kind == "cancel":
            if agent is not None and team == seat:
                continue
            mine = contract_ids.get(int(data[0]))
            if mine is None:
                mismatches.append(f"tick {world.tick}: cancellation of unknown contract {data[0]}")
                continue
            try:
                world.cancel_contract(team, mine)
            except (RuleViolation, KeyError):
                # With a seat replaced, a rival's contract may have had another fate than in the record.
                if agent is None:
                    mismatches.append(f"tick {world.tick}: cancellation of contract {data[0]} rejected")
        elif kind == "tick":
            if world.finished:
                continue
            if playing and when == "last":
                act()
            report = world.step()
            got = (
                sum(st.delivered for st in report.stores.values()), len(report.activated), len(report.expired),
                sum(st.sold for st in report.stores.values()), sum(st.revenue for st in report.stores.values()),
            )
            checked += 1
            if agent is None and (int(data[0]) != world.tick or got != tuple(int(v) for v in data[1:])):
                mismatches.append(f"tick {data[0]}: server {data[1:]}, replay {got}")
            if seat is not None:
                mine = [s for s in world.stores.values() if s.owner == seat]
                series["score"].append(world.score(seat))
                series["rating"].append(statistics.fmean(s.rating for s in mine) if mine else 0.0)
                series["sold"].append(sum(report.stores[s.id].sold for s in mine if s.id in report.stores))
                series["customers"].append(sum(sum(report.stores[s.id].customers) for s in mine if s.id in report.stores))
                series["price"].append(statistics.fmean(s.price or 0 for s in mine) if mine else 0.0)
            if when == "first":
                act()
    scores = {t: world.score(t) for t in rec.teams}
    ranking = sorted(rec.teams, key=lambda t: -scores[t])
    out: dict[str, Any] = {
        "export": rec.name, "seat": seat, "ticks": world.tick, "checked": checked, "mismatches": mismatches,
        "scores": scores, "rejected": rejected, "errors": errors,
    }
    if seat is not None:
        sold = sum(series["sold"])
        out.update({
            "score": scores[seat], "rank": ranking.index(seat) + 1,
            "recorded": int(rec.standings[seat]["finalScore"]), "recorded_rank": int(rec.standings[seat]["rank"]),
            "sold": int(sold), "revenue": world.revenue[seat],
            "price": world.revenue[seat] / sold if sold else 0.0,
            "rating": series["rating"][-1] if series["rating"] else 0.0,
            "customers_first": series["customers"][2] if len(series["customers"]) > 2 else 0,
            "customers_last": series["customers"][-1] if series["customers"] else 0,
            "score_at": {t: int(series["score"][t - 1]) for t in (50, 100, 200, 300, 400) if len(series["score"]) >= t},
        })
    return out


_RECORDS: dict[str, Recorded] = {}


def _job(job: tuple[str, str, dict[str, Any], str]) -> dict[str, Any]:
    """One replay in a worker process (the export is read once per process). A spec may carry
    ``"exact_length": true`` to play its seat with the game length known."""
    folder, seat, spec, when = job
    rec = _RECORDS.get(folder)
    if rec is None:
        rec = _RECORDS[folder] = Recorded(folder)
    spec = dict(spec)
    exact = bool(spec.pop("exact_length", False))
    out = replay(rec, seat, spec, when=when, exact_length=exact)
    out.pop("scores", None)
    out["when"] = when
    return out


def check(rec: Recorded) -> bool:
    """Whether the record, replayed as it is, gives the server's own figures."""
    out = replay(rec)
    worst = max((abs(out["scores"][t] - int(row["finalScore"])) for t, row in rec.standings.items()), default=0)
    exact = not out["mismatches"] and worst == 0 and out["ticks"] == rec.ticks
    print(f"{rec.name[16:]}: {out['checked']} tick-uri verificate, {len(out['mismatches'])} nepotriviri, "
          f"cea mai mare diferență de scor final {worst:,} -> {'EXACT' if exact else 'DIFERIT'}")
    for line in out["mismatches"][:5]:
        print("    ", line)
    return exact


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--export", action="append", required=True)
    ap.add_argument("--spec", action="append", default=[], help="arena spec (JSON); repeatable. None: only the check")
    ap.add_argument("--seats", default="", help="team names separated by ';' (default: every team with two stores)")
    ap.add_argument("--when", default="both", choices=("first", "last", "both"),
                    help="our actions of a tick before or after the rivals' recorded ones (both: each seat twice)")
    ap.add_argument("--stores", type=int, default=2, help="without --seats: every team that owned this many stores")
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--no-check", action="store_true", help="skip the check that the records replay exactly")
    ap.add_argument("--out")
    args = ap.parse_args()
    records = [Recorded(p) for p in args.export]
    if not args.no_check or not args.spec:
        exact = [check(rec) for rec in records]
        if not args.spec:
            return 0 if all(exact) else 1
    whens = ("first", "last") if args.when == "both" else (args.when,)
    results: dict[str, list[dict[str, Any]]] = {}
    labels: list[str] = []
    jobs: list[tuple[str, str, dict[str, Any], str]] = []
    for text in args.spec:
        spec = json.loads(text)
        label = spec.get("label") or spec.get("strategy") or spec.get("name") or spec.get("kind")
        if spec.get("set") and not spec.get("label"):
            label += " " + ",".join(f"{k}={v}" for k, v in spec["set"].items())
        labels.append(label)
        for rec in records:
            wanted = [s for s in args.seats.split(";") if s in rec.teams] if args.seats else [
                t for t, row in rec.standings.items() if int(row["ownedStores"]) == args.stores]
            jobs += [(str(rec.path), seat, {**spec, "label": label}, when) for seat in wanted for when in whens]
    if args.workers > 1:
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            done = list(pool.map(_job, jobs, chunksize=1))
    else:
        done = [_job(job) for job in jobs]
    for label in labels:
        results[label] = []
    for job, out in zip(jobs, done, strict=True):
        results[job[2]["label"]].append(out)
    print()
    print(f"{'varianta':38s} reluări scor mediu   față de înregistrat   loc mediu (înregistrat)  rating  preț   erori  respinse")
    for label, rows in results.items():
        if not rows:
            continue
        ratio = statistics.fmean(r["score"] / r["recorded"] for r in rows if r["recorded"] > 0)
        print(f"{label[:38]:38s} {len(rows):5d}  {statistics.fmean(r['score'] for r in rows):10,.0f}   {100 * (ratio - 1):+15.1f}%   "
              f"{statistics.fmean(r['rank'] for r in rows):9.2f} ({statistics.fmean(r['recorded_rank'] for r in rows):.2f})"
              f"   {statistics.fmean(r['rating'] for r in rows):11.2f}  {statistics.fmean(r['price'] for r in rows):5.1f}"
              f"  {sum(r['errors'] for r in rows):5d}  {sum(r['rejected'] for r in rows):7d}")
        if len(rows) <= 12:
            for r in rows:
                print(f"     {r['export'][16:22]} {r['when']:5s} {r['seat'][:22]:22s} scor {r['score']:>10,d} (înregistrat {r['recorded']:>10,d})  "
                      f"loc {r['rank']:2d} ({r['recorded_rank']:2d})  rating {r['rating']:.2f}  preț {r['price']:.1f}  "
                      f"clienți {r['customers_first']:.0f}->{r['customers_last']:.0f}  la tick 100: {r['score_at'].get(100, 0):,}")
    if args.out:
        Path(args.out).write_text(json.dumps(results, indent=1, default=str), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
