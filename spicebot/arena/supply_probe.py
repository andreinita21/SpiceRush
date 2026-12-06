"""Supply probe: what a strategy's contracts really cost, measured inside simulated games.

    .venv/bin/python -m arena.supply_probe --spec '{"kind":"spicebot","strategy":"apex_predator"}' \
        --field pricewar19 --map sunday40 --games 8 --seed supply-dev

The duel (arena/duel.py) says whether a change wins; this says *why*. It plays the same games as
``arena.apex_bench`` (same seeds, same seats: ``--seed X --field F --map M --auction seq`` here is
the cell ``F:M:seq`` of a bench run with ``--seed X``) with one spec in the focus seat, and reads
the mechanism from the world itself: every contract of every team with its activation, deliveries,
cancellation and refund, shelf overflow, and cash and score along the way.

Nothing in the simulator is changed: the probe subclasses the rules engine's ``World`` in its own
process only to write down what happens (a recorder, not a rule).
"""

from __future__ import annotations

import argparse
import json
import random
import statistics
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from typing import Any

import spicebot.sim.game as sim_game
from arena.apex_bench import FIELDS
from arena.core import base_settings, build_agent, game_params, make_map, merged_params
from arena.duel import FOCUS
from arena.fastsim import expand_roster
from spicebot.core.model import AuctionRules
from spicebot.rules.engine import ACTIVE, QUEUED, Limits, World
from spicebot.runtime.state import beliefs_from
from spicebot.sim.auction import SEQUENTIAL, ZONE_PARALLEL
from spicebot.sim.game import GameConfig, run_game

AUCTIONS = {"seq": SEQUENTIAL, "par": ZONE_PARALLEL}
CHECKPOINTS = (5, 10, 20, 30, 45, 60, 100, 150, 200, 300, 400)
#: Cash under this after a tick counts as a dry tick (less than one tick of a small order).
DRY = 500
PERIODS = ((0, 10), (11, 30), (31, 60), (61, 150), (151, 300), (301, 100_000))


class RecordingWorld(World):
    """The rules engine, unchanged, plus a notebook."""

    current: RecordingWorld | None = None

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.cancelled_at: dict[int, tuple[int, int]] = {}  # contract id -> (tick, refund)
        self.outbid: dict[int, bool] = {}  # activated contract id -> a rival request stayed queued behind it
        self.room_before: dict[int, int] = {}  # contract id -> supplier's free capacity when it was signed
        self.used_log: list[dict[int, int]] = []  # per tick: supplier id -> used capacity
        self.cash_log: dict[int, dict[str, tuple[int, int]]] = {}  # tick -> team -> (cash, score)
        self.delivered: dict[str, int] = defaultdict(int)
        self.wasted: dict[str, int] = defaultdict(int)
        self.sold: dict[str, int] = defaultdict(int)
        self.willing: dict[str, int] = defaultdict(int)
        self.short_ticks: dict[str, int] = defaultdict(int)
        self.revenue_log: dict[str, int] = defaultdict(int)
        self.min_cash: dict[str, tuple[int, int]] = {}  # team -> (lowest cash after a tick, that tick)
        self.dry_ticks: dict[str, int] = defaultdict(int)  # team -> ticks ended with less than DRY cash
        RecordingWorld.current = self

    def submit_contract(self, team: str, supplier_id: int, store_id: int, qty: int, price: int, duration: int):  # type: ignore[no-untyped-def]
        free = self.suppliers[supplier_id].free if supplier_id in self.suppliers else 0
        contract = super().submit_contract(team, supplier_id, store_id, qty, price, duration)
        self.room_before[contract.id] = free
        return contract

    def cancel_contract(self, team: str, contract_id: int) -> int:
        refund = super().cancel_contract(team, contract_id)
        self.cancelled_at[contract_id] = (self.tick, refund)
        return refund

    def step(self):  # type: ignore[no-untyped-def]
        report = super().step()
        waiting: dict[int, list[Any]] = defaultdict(list)
        for c in self.contracts.values():
            if c.status == QUEUED:
                waiting[c.supplier_id].append(c)
        for cid in report.activated:
            c = self.contracts[cid]
            self.outbid[cid] = any(o.team != c.team for o in waiting.get(c.supplier_id, ()))
        self.used_log.append({s.id: s.used for s in self.suppliers.values()})
        target = self.params.fulfillment_target
        for store_id, st in report.stores.items():
            owner = self.stores[store_id].owner
            if owner is None:
                continue
            self.delivered[owner] += st.delivered
            self.wasted[owner] += st.wasted
            self.sold[owner] += st.sold
            self.willing[owner] += st.willing
            self.revenue_log[owner] += st.revenue
            self.short_ticks[owner] += st.willing > 0 and st.sold < target * st.willing
        for t, cash in self.balance.items():
            if t not in self.min_cash or cash < self.min_cash[t][0]:
                self.min_cash[t] = (cash, self.tick)
            self.dry_ticks[t] += cash < DRY
        if self.tick in CHECKPOINTS or self.finished:
            self.cash_log[self.tick] = {t: (self.balance[t], self.score(t)) for t in self.balance}
        return report


def _team_sheet(world: RecordingWorld, team: str) -> dict[str, Any]:
    """The supply ledger of one team, from the world's contracts."""
    list_price = {s.id: s.price for s in world.suppliers.values()}
    cheapest = min(list_price.values())
    end = world.tick
    paid = refunded = live_value = 0
    unit_ticks_paid = unit_ticks_delivered = 0
    by_tier: dict[int, int] = defaultdict(int)  # list price -> units delivered
    offer_units = list_units = 0
    never = late = n = cancelled_queued = 0
    lost_in_queue = queue_cancel_loss = 0
    premium_units = premium_wasted_units = premium_credits = premium_wasted_credits = 0
    durations: dict[tuple[int, int], list[tuple[int, int]]] = defaultdict(list)
    for c in world.contracts.values():
        if c.team != team:
            continue
        n += 1
        cost = c.price * c.qty * c.duration
        paid += cost
        unit_ticks_paid += c.qty * c.duration
        cancel = world.cancelled_at.get(c.id)
        if cancel is not None:
            refunded += cancel[1]
        elif c.status in (QUEUED, ACTIVE):
            live_value += world.refund_value(c)
        deliveries = 0
        if c.start_tick is None:
            never += 1
            if cancel is not None:
                cancelled_queued += 1
                queue_cancel_loss += cost - cancel[1]
            elif c.status not in (QUEUED, ACTIVE):
                lost_in_queue += cost
        else:
            last = min(c.end_tick, end, cancel[0] if cancel is not None else c.end_tick)
            deliveries = max(0, last - c.start_tick)
            if c.start_tick > c.submitted_tick + 1:
                late += 1
        units = c.qty * deliveries
        unit_ticks_delivered += units
        by_tier[list_price[c.supplier_id]] += units
        offer_units += units * c.price
        list_units += units * list_price[c.supplier_id]
        extra = c.price - list_price[c.supplier_id]
        if extra > 0 and c.start_tick is not None:
            premium_units += units
            premium_credits += units * extra
            # The premium bought priority only if somebody was left waiting behind this contract;
            # it bought nothing if the contract found room that nobody else asked for.
            if not world.outbid.get(c.id, False):
                premium_wasted_units += units
                premium_wasted_credits += units * extra
        for lo, hi in PERIODS:
            if lo <= c.submitted_tick <= hi:
                durations[(lo, hi)].append((c.duration, deliveries))
    stock = sum((s.stock or 0) for s in world.stores.values() if s.owner == team)
    delivered = unit_ticks_delivered or 1
    net = paid - refunded - live_value
    return {
        "team": team,
        "contracts": n,
        "never_activated": never,
        "cancelled_queued": cancelled_queued,
        "activated_late": late,
        "lost_in_queue": lost_in_queue,
        "queue_cancel_loss": queue_cancel_loss,
        "paid": paid,
        "refunded": refunded,
        "live_value": live_value,
        "units_contracted_delivered": unit_ticks_delivered,
        "units_on_shelf": world.delivered[team],
        "wasted": world.wasted[team],
        "sold": world.sold[team],
        "willing": world.willing[team],
        "short_ticks": world.short_ticks[team],
        "revenue": world.revenue_log[team],
        "end_stock": stock,
        "list_per_unit": list_units / delivered,
        "offer_per_unit": offer_units / delivered,
        "net_per_unit": net / delivered,
        "overhead": net / delivered / (offer_units / delivered) - 1 if offer_units else 0.0,
        "paid_ticks_delivered": unit_ticks_delivered / unit_ticks_paid if unit_ticks_paid else 0.0,
        "tier_share": {str(k): v / delivered for k, v in sorted(by_tier.items())},
        "cheap_share": by_tier.get(cheapest, 0) / delivered,
        "premium_units": premium_units / delivered,
        "premium_wasted_units": premium_wasted_units / delivered,
        "premium_credits": premium_credits,
        "premium_wasted_credits": premium_wasted_credits,
        "durations": {
            f"{lo}-{hi if hi < 10_000 else 'end'}": {
                "n": len(v),
                "median": statistics.median(d for d, _ in v),
                "delivered": sum(x for _, x in v) / sum(d for d, _ in v),
            }
            for (lo, hi), v in sorted(durations.items())
        },
        "min_cash": world.min_cash.get(team, (0, 0))[0],
        "min_cash_tick": world.min_cash.get(team, (0, 0))[1],
        "dry_ticks": world.dry_ticks[team],
        "cash": {str(t): row[team][0] for t, row in sorted(world.cash_log.items())},
        "score": {str(t): row[team][1] for t, row in sorted(world.cash_log.items())},
    }


def play(job: dict[str, Any]) -> dict[str, Any]:
    """One game with the focus spec; mirrors ``arena.fastsim.play_one`` so the games are the same."""
    sim_game.World = RecordingWorld  # type: ignore[misc]
    settings = base_settings()
    p = merged_params(job["params"])
    seats = job["seats"]
    seed = job["seed"]
    rng = random.Random(f"{seed}/seats")
    order = list(range(len(seats)))
    rng.shuffle(order)
    game_map = make_map(p, len(seats), seed)
    sim = settings.simulation
    rules = AuctionRules(
        int(p["startingBalance"]), int(p["auctionRoundDurationSeconds"]), int(p["auctionPollIntervalMs"]),
        int(p["auctionBidCooldownMs"]), int(p["auctionMaxStoresPerTeam"]), sim.min_bid, sim.max_bid,
    )
    config = GameConfig(
        params=game_params(p),
        playing_ticks=int(p["playingTicks"]),
        rules=rules,
        auction_strategy=ZONE_PARALLEL if p["auctionStrategy"] == "ZONE_PARALLEL" else SEQUENTIAL,
        reveal_game_length=bool(p["announceLength"]),
        limits=Limits(sim.max_live_contracts, sim.max_total_contracts),
        beliefs=beliefs_from(settings.overrides, settings.priors),
        membership_known=True,
    )
    strategy = dict(settings.strategy)
    agents = {}
    for idx in order:
        seat = seats[idx]
        agents[seat["team"]] = build_agent(seat["spec"], strategy, random.Random(f"{seed}/agent/{idx}"))
    focus_team = next(seat["team"] for seat in seats if seat["entry"] == FOCUS)
    natural: dict[str, int] = {}
    original = sim_game.run_auction
    cash_after = job.get("cash_after")

    def auction_then_cash(world, agents, *a, **kw):  # type: ignore[no-untyped-def]
        out = original(world, agents, *a, **kw)
        natural["cash"] = world.balance[focus_team]
        if cash_after is not None:
            # Same stores, another purse: the focus team starts the shop with ``cash_after``.
            world.balance[focus_team] = int(cash_after)
        return out

    sim_game.run_auction = auction_then_cash
    try:
        result = run_game(game_map, agents, config, random.Random(f"{seed}/game"))
    finally:
        sim_game.run_auction = original
    world = RecordingWorld.current
    assert world is not None
    teams = [t.team for t in result.ranking()] if job.get("all_teams") else [FOCUS]
    sheets = []
    for t in teams:
        sheet = _team_sheet(world, t)
        r = result.teams[t]
        known = getattr(agents[t], "_supply_known", None)
        sheet["module_errors"] = getattr(agents[t], "_supply_errors", 0)
        sheet["learned"] = {} if known is None else {
            "premium": dict(known.premium), "swap_premium": dict(known.swap_premium),
            "lost": dict(known.lost), "won": dict(known.won),
            "renewed": dict(known.renewed), "renewals_lost": dict(known.renewals_lost),
            "stood": dict(known.stood), "stood_in_vain": dict(known.stood_in_vain)}
        if job.get("ledger"):
            prices = {s.id: s.price for s in world.suppliers.values()}
            sheet["ledger"] = [
                {"id": c.id, "signed": c.submitted_tick, "supplier": c.supplier_id, "list": prices[c.supplier_id],
                 "qty": c.qty, "offer": c.price, "duration": c.duration, "start": c.start_tick, "end": c.end_tick,
                 "cancelled": world.cancelled_at.get(c.id, (None, 0))[0], "refund": world.cancelled_at.get(c.id, (None, 0))[1]}
                for c in world.contracts.values() if c.team == t]
        sheet.update(rank=r.rank, final_score=r.score, stores=r.stores, paid_at_auction=r.paid_at_auction,
                     customers=r.customers, rejected=r.rejected_actions, errors=r.agent_errors,
                     decision_ms_mean=r.decision_ms_total / max(1, r.decisions), decision_ms_max=r.decision_ms_max)
        sheets.append(sheet)
    cheapest = min(s.price for s in world.suppliers.values())
    cheap_ids = [s.id for s in world.suppliers.values() if s.price == cheapest]
    cheap_capacity = sum(world.suppliers[i].capacity for i in cheap_ids)
    usage = {
        str(t): sum(world.used_log[t - 1][i] for i in cheap_ids) / cheap_capacity
        for t in (3, 10, 50, 100, 200, 300, 400, len(world.used_log) - 1)
        if 0 < t <= len(world.used_log)
    }
    return {"index": job["index"], "seed": seed, "sheets": sheets, "cheap_usage": usage,
            "natural_cash": natural.get("cash"), "cash_after": cash_after,
            "suppliers": sorted((s.price, s.capacity) for s in world.suppliers.values())}


def _mean(values: list[float]) -> float:
    return statistics.fmean(values) if values else float("nan")


def render(label: str, sheets: list[dict[str, Any]]) -> str:
    n = len(sheets)
    if not n:
        return f"{label}: nothing"
    def m(key: str) -> float:
        return _mean([float(s[key]) for s in sheets])
    lines = [f"{label}: {n} games, rank {m('rank'):.2f}, score {m('final_score'):,.0f}, customers {m('customers'):.0f}"]
    lines.append(
        f"  net cost / delivered unit {m('net_per_unit'):.2f} (list {m('list_per_unit'):.2f}, offer {m('offer_per_unit'):.2f}, "
        f"overhead over offer {100 * m('overhead'):.1f}%), cheapest-tier share {100 * m('cheap_share'):.0f}%"
    )
    tiers: dict[str, list[float]] = defaultdict(list)
    for s in sheets:
        for k, v in s["tier_share"].items():
            tiers[k].append(v)
    lines.append("  units by list price: " + ", ".join(f"{k}: {100 * sum(v) / n:.0f}%" for k, v in sorted(tiers.items(), key=lambda x: int(x[0]))))
    lines.append(
        f"  contracts {m('contracts'):.0f} (never activated {m('never_activated'):.1f}, late {m('activated_late'):.1f}, "
        f"lost whole in queue {m('lost_in_queue'):,.0f} credits, lost cancelling queued ones {m('queue_cancel_loss'):,.0f} credits); paid unit-ticks delivered {100 * m('paid_ticks_delivered'):.1f}%"
    )
    lines.append(
        f"  premium: on {100 * m('premium_units'):.0f}% of units, {m('premium_credits'):,.0f} credits; "
        f"bought nothing on {100 * m('premium_wasted_units'):.0f}% of units, {m('premium_wasted_credits'):,.0f} credits"
    )
    lines.append(
        f"  wasted {m('wasted'):,.0f} units ({100 * m('wasted') / max(1.0, m('units_contracted_delivered')):.2f}%), "
        f"served {100 * m('sold') / max(1.0, m('willing')):.1f}% of willing, short store-ticks {m('short_ticks'):.0f}, "
        f"end stock {m('end_stock'):.0f}"
    )
    periods: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for s in sheets:
        for k, v in s["durations"].items():
            periods[k].append(v)
    lines.append("  contract length (median) and paid ticks delivered, by signing tick: " + " | ".join(
        f"t{k}: n={_mean([v['n'] for v in vs]):.0f} D={statistics.median(v['median'] for v in vs):.0f} "
        f"{100 * _mean([v['delivered'] for v in vs]):.0f}%"
        for k, vs in sorted(periods.items(), key=lambda x: int(x[0].split('-')[0]))))
    ticks = sorted({int(t) for s in sheets for t in s["cash"]})
    lines.append(f"  lowest cash {m('min_cash'):,.0f} (tick {m('min_cash_tick'):.0f}), ticks under {DRY} cash {m('dry_ticks'):.0f}")
    lines.append("  cash:  " + "  ".join(f"t{t} {_mean([s['cash'][str(t)] for s in sheets if str(t) in s['cash']]):,.0f}" for t in ticks))
    lines.append("  score: " + "  ".join(f"t{t} {_mean([s['score'][str(t)] for s in sheets if str(t) in s['score']]):,.0f}" for t in ticks))
    lines.append(f"  rejected actions {sum(s['rejected'] for s in sheets)}, errors {sum(s['errors'] for s in sheets)}, "
                 f"module gave up {sum(s.get('module_errors', 0) for s in sheets)}, "
                 f"decision {m('decision_ms_mean'):.2f} ms mean, {max(s['decision_ms_max'] for s in sheets):.0f} ms max")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="Supply mechanism of one spec in the focus seat of simulated games")
    ap.add_argument("--spec", action="append", required=True, help="focus spec (JSON); repeat to compare on the same games")
    ap.add_argument("--field", default="pricewar19", choices=sorted(FIELDS))
    ap.add_argument("--map", default="sunday40", help="generated, default, sunday40, practice13, practice17")
    ap.add_argument("--auction", default="seq", choices=sorted(AUCTIONS))
    ap.add_argument("--ticks", type=int, default=500)
    ap.add_argument("--games", type=int, default=8)
    ap.add_argument("--seed", default="supply-dev")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--all-teams", action="store_true", help="print every team's ledger (first spec only)")
    ap.add_argument("--param", action="append", default=[], help="another game parameter, key=value (JSON)")
    ap.add_argument("--ledger", action="store_true", help="keep every contract of the listed teams in the --out file")
    ap.add_argument("--out", default=None)
    ap.add_argument("--cash-after", type=int, default=None, help="the focus team's cash once the auction is over (same stores)")
    args = ap.parse_args()
    extra = {k: json.loads(v) for k, v in (item.split("=", 1) for item in args.param)}
    params = merged_params({"map": args.map, "playingTicks": args.ticks, "auctionStrategy": AUCTIONS[args.auction],
                            "announceLength": False, "auctionRoundDurationSeconds": 2, **extra})
    cell = f"{args.field}:{args.map}:{args.auction}"
    report: dict[str, Any] = {"cell": cell, "seed": args.seed, "ticks": args.ticks, "specs": {}}
    for raw in args.spec:
        spec = json.loads(raw)
        seats = expand_roster([{"kind": "spicebot", "label": FOCUS}, *FIELDS[args.field]])
        for s in seats:
            if s["entry"] == FOCUS:
                s["spec"] = spec
        jobs = [{"index": i, "seed": f"{args.seed}/{cell}/{args.ticks}/g{i}", "seats": seats, "params": params,
                 "all_teams": args.all_teams, "ledger": args.ledger, "cash_after": args.cash_after}
                for i in range(args.games)]
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            games = list(pool.map(play, jobs))
        report["specs"][raw] = games
        focus = [next(s for s in g["sheets"] if s["team"] == FOCUS) for g in games]
        print(render(f"{cell} {args.ticks} ticks, seed {args.seed}\n{raw}", focus))
        usage: dict[str, list[float]] = defaultdict(list)
        for g in games:
            for t, v in g["cheap_usage"].items():
                usage[t].append(v)
        print("  cheapest suppliers in use: " + "  ".join(f"t{t} {100 * _mean(v):.0f}%" for t, v in sorted(usage.items(), key=lambda x: int(x[0]))))
        if args.all_teams:
            by_entry: dict[str, list[dict[str, Any]]] = defaultdict(list)
            for g in games:
                for s in g["sheets"]:
                    by_entry[s["team"].split(" #")[0]].append(s)
            for entry, sheets in sorted(by_entry.items(), key=lambda kv: _mean([s["rank"] for s in kv[1]])):
                if entry != FOCUS:
                    print(render(entry, sheets))
        print(flush=True)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            json.dump(report, fh, default=str)
    return 0


if __name__ == "__main__":
    sys.exit(main())
