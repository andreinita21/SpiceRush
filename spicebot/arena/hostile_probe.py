"""Red-team probe: the same games with and without attackers, and the numbers behind the result.

    .venv/bin/python -m arena.hostile_probe --base arena20 --hostile hostile_supply19 \
        --map sunday40 --auction seq --ticks 300 --games 12 --workers 2 --seed redteam-dev

``arena/duel.py`` changes the bot in the focus seat and keeps the field; this changes the field and
keeps the bot. Every game is played once per line-up (``--base`` and each ``--hostile``) with the
same seed, map and focus bot, so the difference between two line-ups is what the attackers did.
The attackers take the seats of the rivals a hostile line-up names in ``REPLACED`` (arena/duel.py).

Besides rank and score it reports what an attack is supposed to move, for the focus seat and for
every team whose name starts with ``hostile``: what was paid per customer at the auction, the bids
the focus placed and lost, the net cost of a delivered unit, the share of goods that came from the
cheapest suppliers, contracts cancelled while still queued (and what that cost), the price and the
rating against the zone, stock-outs, and the score along the way.

The game loop is a copy of ``spicebot.sim.game.run_game`` with counters added around it; the
simulator and the bots are not touched, and a game played here gives the same result as there.
"""

from __future__ import annotations

import argparse
import json
import random
import statistics
import sys
import time
import traceback
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

from arena.core import (
    VAR,
    base_settings,
    build_agent,
    dumps,
    game_params,
    make_map,
    merged_params,
    validate_spec,
)
from arena.duel import FIELDS, FOCUS, SAVED_MAPS
from arena.fastsim import expand_roster
from spicebot.api.contract import CLASS_DNQ
from spicebot.core.model import AuctionRules, CancelContract, SetPrice, SubmitContract
from spicebot.rules.engine import ACTIVE, QUEUED, Limits, RuleViolation, World
from spicebot.runtime.state import beliefs_from
from spicebot.sim.adapter import observe, shared_view
from spicebot.sim.auction import SEQUENTIAL, ZONE_PARALLEL, run_auction
from spicebot.sim.game import GameConfig

AUCTIONS = {"seq": SEQUENTIAL, "par": ZONE_PARALLEL}
HOSTILE_PREFIX = "hostile"
#: Ticks at which ratings and scores are sampled (the last tick is always added).
MARKS = (25, 50, 100, 150, 200, 300, 400)


class _BidRecorder:
    """Wraps an agent to note the bids it places (the simulator does not keep them per team)."""

    def __init__(self, agent: Any) -> None:
        self._agent = agent
        self.name = getattr(agent, "name", type(agent).__name__)
        self.bids: dict[int, int] = {}  # store id -> highest amount bid

    def auction_bid(self, obs: Any, rnd: Any, *, final: bool) -> int | None:
        amount = self._agent.auction_bid(obs, rnd, final=final)
        if amount is not None and rnd.store_id is not None:
            self.bids[rnd.store_id] = max(self.bids.get(rnd.store_id, 0), amount)
        return amount

    def actions(self, obs: Any) -> Any:
        return self._agent.actions(obs)


def _new_track() -> dict[str, Any]:
    return {
        "spend": 0, "refund": 0, "queued_cancels": 0, "queued_cancel_loss": 0, "active_cancels": 0,
        "contracts": 0, "late_activations": 0, "delivered": 0, "wasted": 0, "sold": 0, "willing": 0,
        "revenue": 0, "short_ticks": 0, "closed_ticks": 0, "store_ticks": 0,
        "by_list": defaultdict(int), "price_units": 0.0, "rival_price_units": 0.0, "rival_units": 0,
        "ratings": {}, "scores": {}, "rejected": 0, "errors": 0, "offer_units": 0.0, "duration_sum": 0,
    }


def run_probed(game_map: Any, agents: dict[str, Any], config: GameConfig, rng: random.Random,
               tracked: set[str]) -> dict[str, Any]:
    """One game, as ``run_game`` plays it, with the counters of ``tracked`` teams."""
    zones, stores, suppliers = game_map.fresh(config.params.initial_rating)
    world = World(config.params, playing_ticks=config.playing_ticks, zones=zones, stores=stores,
                  suppliers=suppliers, balances=dict.fromkeys(agents, config.rules.starting_balance),
                  limits=config.limits)
    recorders = {t: _BidRecorder(agents[t]) for t in tracked}
    playing = {**agents, **recorders}
    auction = run_auction(world, playing, config.rules, rng, strategy=config.auction_strategy,
                          reveal_game_length=config.reveal_game_length,
                          membership_known=config.membership_known, beliefs=config.beliefs)
    owned = {t: [s.id for s in world.stores_of(t)] for t in agents}
    classification = {t: CLASS_DNQ for t in agents if not owned[t]}
    customers: dict[str, float] = dict.fromkeys(agents, 0.0)
    store_customers: dict[int, float] = defaultdict(float)
    for zone in world.zones:
        open_stores = [world.stores[i] for i in zone.store_ids if world.stores[i].owner is not None]
        for store in open_stores:
            customers[store.owner] += zone.population / len(open_stores)  # type: ignore[index]
            store_customers[store.id] += zone.population / len(open_stores)
    price_of = {r.store_id: r.price for r in auction.rounds}
    winner_of = {r.store_id: r.winner for r in auction.rounds}
    order_of = {r.store_id: i for i, r in enumerate(auction.rounds)}
    track = {t: _new_track() for t in tracked}
    for t in tracked:
        rec = recorders[t]
        lost = {sid: amount for sid, amount in rec.bids.items() if winner_of.get(sid) != t}
        track[t]["auction"] = {
            "stores": [{"id": sid, "price": price_of.get(sid, 0), "round": order_of.get(sid, -1),
                        "customers": round(store_customers[sid], 1)} for sid in owned[t]],
            "bids": len(rec.bids),
            "lost": len(lost),
            "lost_to_hostile": sum(1 for sid in lost if str(winner_of.get(sid) or "").startswith(HOSTILE_PREFIX)),
            "lost_by_one": sum(1 for sid, amount in lost.items() if 0 < price_of.get(sid, 0) - amount <= 1),
            "rounds": len(auction.rounds),
            "unsold": sum(1 for r in auction.rounds if r.winner is None),
        }
    cheapest = min((s.price for s in world.suppliers.values()), default=0)
    zone_of: dict[int, list[int]] = defaultdict(list)
    for z in world.zones:
        for sid in z.store_ids:
            zone_of[sid].append(z.id)
    for t in tracked:
        # Stores of this team that share a zone with a store of a hostile team (another one).
        near = 0
        for sid in owned[t]:
            near += any(
                str(world.stores[other].owner or "").startswith(HOSTILE_PREFIX) and world.stores[other].owner != t
                for z in world.zones if sid in z.store_ids for other in z.store_ids if other != sid
            )
        track[t]["auction"]["hostile_neighbours"] = near
    order = list(agents)
    target = config.params.fulfillment_target
    marks = {*MARKS, config.playing_ticks}
    errors = dict(auction.agent_errors)
    rejected = dict.fromkeys(agents, 0)
    sold_total: dict[str, int] = dict.fromkeys(agents, 0)
    wasted_total: dict[str, int] = dict.fromkeys(agents, 0)
    while not world.finished:
        view = shared_view(world, classification)
        rng.shuffle(order)
        for team in order:
            obs = observe(world, team, auction=config.rules, beliefs=config.beliefs,
                          reveal_game_length=config.reveal_game_length, classifications=classification,
                          shared=view, closing_bids=auction.closing_bids, closing_prices=auction.closing_prices)
            try:
                actions = list(agents[team].actions(obs))
            except Exception:
                errors[team] += 1
                actions = []
            tr = track.get(team)
            for action in actions:
                before = world.balance[team]
                status = None
                if isinstance(action, CancelContract) and action.contract_id in world.contracts:
                    c = world.contracts[action.contract_id]
                    status = c.status
                    full = c.price * c.qty * c.duration
                try:
                    if isinstance(action, SetPrice):
                        world.set_price(team, action.store_id, action.price)
                    elif isinstance(action, SubmitContract):
                        world.submit_contract(team, action.supplier_id, action.store_id, action.qty,
                                              action.price, action.duration)
                    elif isinstance(action, CancelContract):
                        world.cancel_contract(team, action.contract_id)
                    else:
                        raise RuleViolation("INVALID", f"unknown action {action!r}")
                except RuleViolation:
                    rejected[team] += 1
                    continue
                if tr is None:
                    continue
                delta = world.balance[team] - before
                if isinstance(action, SubmitContract):
                    tr["spend"] -= delta
                    tr["contracts"] += 1
                    tr["offer_units"] += action.qty * action.duration
                    tr["duration_sum"] += action.duration
                elif isinstance(action, CancelContract):
                    tr["refund"] += delta
                    if status == QUEUED:
                        tr["queued_cancels"] += 1
                        tr["queued_cancel_loss"] += full - delta
                    elif status == ACTIVE:
                        tr["active_cancels"] += 1
        # What delivers on this tick: contracts that are ACTIVE now (before the step).
        delivering: dict[str, dict[int, int]] = {t: defaultdict(int) for t in tracked}
        for c in world.contracts.values():
            if c.status == ACTIVE and c.team in tracked:
                delivering[c.team][world.suppliers[c.supplier_id].price] += c.qty
        queued_before = {c.id for c in world.contracts.values() if c.status == QUEUED and c.team in tracked}
        report = world.step()
        for cid in queued_before:
            c = world.contracts[cid]
            if c.status == QUEUED and world.tick >= c.submitted_tick + 2:
                track[c.team]["late_activations"] += 1  # still waiting a tick after it could first have activated
        for store_id, st in report.stores.items():
            owner = world.stores[store_id].owner
            if owner is None:
                continue
            sold_total[owner] += st.sold
            wasted_total[owner] += st.wasted
        for t in tracked:
            tr = track[t]
            for list_price, qty in delivering[t].items():
                tr["by_list"][list_price] += qty
            for sid in owned[t]:
                st = report.stores.get(sid)
                store = world.stores[sid]
                if st is None:
                    continue
                tr["store_ticks"] += 1
                tr["delivered"] += st.delivered
                tr["wasted"] += st.wasted
                tr["sold"] += st.sold
                tr["willing"] += st.willing
                tr["revenue"] += st.revenue
                tr["short_ticks"] += st.willing > 0 and st.sold < target * st.willing
                tr["closed_ticks"] += st.willing == 0
                tr["price_units"] += (store.price or 0) * st.sold
                # Rival stores of the same zones: what they sold and at what price.
                for zid in zone_of[sid]:
                    for other in next(z for z in world.zones if z.id == zid).store_ids:
                        o = world.stores[other]
                        ost = report.stores.get(other)
                        if o.owner in (None, t) or ost is None or ost.sold <= 0:
                            continue
                        tr["rival_price_units"] += (o.price or 0) * ost.sold
                        tr["rival_units"] += ost.sold
            if world.tick in marks:
                mine = [world.stores[sid].rating for sid in owned[t]]
                tr["ratings"][world.tick] = round(statistics.fmean(mine), 3) if mine else None
                tr["scores"][world.tick] = world.score(t)
    scores = {t: world.score(t) for t in agents}
    ordered = sorted(agents, key=lambda t: (t in classification, -scores[t], t))
    rank = {t: i for i, t in enumerate(ordered, 1)}
    budget = config.rules.starting_balance
    rows = [{
        "team": t, "rank": rank[t], "score": scores[t], "nw": scores[t] / budget, "dnq": t in classification,
        "stores": len(owned[t]), "paid": auction.paid[t] / budget, "customers": customers[t],
        "sold": sold_total[t], "wasted": wasted_total[t], "rejected": rejected[t], "errors": errors[t],
    } for t in ordered]
    mech = {}
    for t in tracked:
        tr = track[t]
        live = sum(world.refund_value(c) for c in world.contracts.values() if c.team == t and c.live)
        net = tr["spend"] - tr["refund"] - live
        units = sum(tr["by_list"].values())
        mech[t] = {
            **tr["auction"],
            "paid": auction.paid[t],
            "customers": round(customers[t], 1),
            "paid_per_customer": round(auction.paid[t] / customers[t], 1) if customers[t] else None,
            "unit_cost": round(net / tr["delivered"], 3) if tr["delivered"] else None,
            "cheap_share": round(tr["by_list"].get(cheapest, 0) / units, 3) if units else None,
            "mean_offer_len": round(tr["duration_sum"] / tr["contracts"], 1) if tr["contracts"] else None,
            "contracts": tr["contracts"],
            "queued_cancels": tr["queued_cancels"],
            "queued_cancel_loss": tr["queued_cancel_loss"],
            "active_cancels": tr["active_cancels"],
            "late_ticks": tr["late_activations"],
            "delivered": tr["delivered"],
            "wasted": tr["wasted"],
            "sold": tr["sold"],
            "fulfilment": round(tr["sold"] / tr["willing"], 3) if tr["willing"] else None,
            "short_share": round(tr["short_ticks"] / tr["store_ticks"], 3) if tr["store_ticks"] else None,
            "closed_share": round(tr["closed_ticks"] / tr["store_ticks"], 3) if tr["store_ticks"] else None,
            "price": round(tr["price_units"] / tr["sold"], 2) if tr["sold"] else None,
            "rival_price": round(tr["rival_price_units"] / tr["rival_units"], 2) if tr["rival_units"] else None,
            "profit_per_customer": round((tr["revenue"] - net) / customers[t], 1) if customers[t] else None,
            "ratings": tr["ratings"],
            "scores": tr["scores"],
            # What the opponent itself counted (hostile opponents keep a ``counters`` dict).
            "counters": {k: v for k, v in (getattr(agents[t], "counters", None) or {}).items()
                         if isinstance(v, (int, float))},
        }
    return {"rows": rows, "mech": mech, "stores_owned": sum(len(v) for v in owned.values())}


def _setup(job: dict[str, Any]) -> tuple[Any, dict[str, Any], GameConfig, str, dict[str, str], dict[str, int]]:
    """The game of a job, built as every arm builds it: map, agents in their seats, configuration."""
    settings = base_settings()
    p = merged_params(job["params"])
    seats = job["seats"]
    seed = job["seed"]
    rng = random.Random(f"{seed}/seats")
    order = list(range(len(seats)))
    rng.shuffle(order)
    game_map = make_map(p, len(seats), seed)
    sim = settings.simulation
    rules = AuctionRules(int(p["startingBalance"]), int(p["auctionRoundDurationSeconds"]),
                         int(p["auctionPollIntervalMs"]), int(p["auctionBidCooldownMs"]),
                         int(p["auctionMaxStoresPerTeam"]), sim.min_bid, sim.max_bid)
    config = GameConfig(
        params=game_params(p), playing_ticks=int(p["playingTicks"]), rules=rules,
        auction_strategy=ZONE_PARALLEL if p["auctionStrategy"] == "ZONE_PARALLEL" else SEQUENTIAL,
        reveal_game_length=bool(p["announceLength"]),
        limits=Limits(sim.max_live_contracts, sim.max_total_contracts),
        beliefs=beliefs_from(settings.overrides, settings.priors), membership_known=True,
    )
    strategy = dict(settings.strategy)
    agents, entry_of, seat_of = {}, {}, {}
    for idx in order:
        seat = seats[idx]
        agents[seat["team"]] = build_agent(seat["spec"], strategy, random.Random(f"{seed}/agent/{idx}"))
        entry_of[seat["team"]] = seat["entry"]
        seat_of[seat["team"]] = idx
    return game_map, agents, config, seed, entry_of, seat_of


def play_probe(job: dict[str, Any]) -> dict[str, Any]:
    """One game of one line-up, in a worker process. Never raises."""
    started = time.perf_counter()
    try:
        if job.get("auction_only"):
            return {"index": job["index"], "arm": job["arm"], "seed": job["seed"], **auction_probe(job),
                    "wall_s": round(time.perf_counter() - started, 2), "error": None}
        game_map, agents, config, seed, entry_of, seat_of = _setup(job)
        tracked = {t for t in agents if t == FOCUS or t.startswith(HOSTILE_PREFIX)} | set(job.get("track", ()))
        out = run_probed(game_map, agents, config, random.Random(f"{seed}/game"), tracked & set(agents))
        for row in out["rows"]:
            row["entry"] = entry_of[row["team"]]
            row["seat"] = seat_of[row["team"]]
        return {"index": job["index"], "arm": job["arm"], "seed": seed, **out,
                "wall_s": round(time.perf_counter() - started, 2), "error": None}
    except Exception as exc:
        return {"index": job["index"], "arm": job["arm"], "seed": job["seed"], "rows": [], "mech": {},
                "error": f"{type(exc).__name__}: {exc}\n{traceback.format_exc(limit=8)}",
                "wall_s": round(time.perf_counter() - started, 2)}


def auction_probe(job: dict[str, Any]) -> dict[str, Any]:
    """The auction of a job alone (the same auction the whole game would open with): what every
    team bought, and the focus's bids round by round. Some hundred times faster than a game."""
    game_map, agents, config, seed, entry_of, _ = _setup(job)
    zones, stores, suppliers = game_map.fresh(config.params.initial_rating)
    world = World(config.params, playing_ticks=config.playing_ticks, zones=zones, stores=stores,
                  suppliers=suppliers, balances=dict.fromkeys(agents, config.rules.starting_balance),
                  limits=config.limits)
    recorders = {t: _BidRecorder(a) for t, a in agents.items()}
    auction = run_auction(world, recorders, config.rules, random.Random(f"{seed}/game"),
                          strategy=config.auction_strategy, reveal_game_length=config.reveal_game_length,
                          membership_known=config.membership_known, beliefs=config.beliefs)
    customers: dict[int, float] = defaultdict(float)
    for zone in world.zones:
        open_stores = [sid for sid in zone.store_ids if world.stores[sid].owner is not None]
        for sid in open_stores:
            customers[sid] += zone.population / len(open_stores)
    potential = {sid: round(sum(z.population / len(z.store_ids) for z in world.zones if sid in z.store_ids), 1)
                 for sid in world.stores}
    focus_held, rounds = 0, []
    for r in auction.rounds:
        rounds.append({"store": r.store_id, "winner": r.winner, "price": r.price, "outcome": r.outcome,
                       "potential": potential[r.store_id], "customers": round(customers[r.store_id], 1),
                       "focus_held": focus_held,
                       "focus_bid": recorders[FOCUS].bids.get(r.store_id) if FOCUS in recorders else None})
        focus_held += r.winner == FOCUS
    teams = {}
    for t in agents:
        mine = [s.id for s in world.stores_of(t)]
        teams[t] = {"entry": entry_of[t], "stores": len(mine), "customers": round(sum(customers[s] for s in mine), 1),
                    "paid": auction.paid[t], "cash": world.balance[t], "bids": len(recorders[t].bids),
                    "counters": {k: v for k, v in (getattr(agents[t], "counters", None) or {}).items()
                                 if isinstance(v, (int, float))}}
    return {"teams": teams, "rounds": rounds, "unsold": sum(1 for r in auction.rounds if r.winner is None),
            "errors": {t: n for t, n in auction.agent_errors.items() if n},
            "refused": {t: n for t, n in auction.refused_bids.items() if n}}


def _wilson(k: int, n: int) -> tuple[float, float]:
    """95% Wilson interval of a proportion k/n."""
    if n == 0:
        return float("nan"), float("nan")
    z = 1.96
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / (1 + z * z / n)
    return max(0.0, centre - half), min(1.0, centre + half)


def render_auctions(title: str, records: list[dict[str, Any]], arms: list[str]) -> str:
    """Auction-only summary: how often the focus ends with no store or one, what it holds, paired
    against the first arm; and the hostile teams' purchases."""
    by: dict[str, dict[int, dict[str, Any]]] = {a: {} for a in arms}
    lines = [title, ""]
    for r in records:
        if r.get("error"):
            lines.append(f"FAILED {r['arm']}#{r['index']}: {r['error']}")
        else:
            by[r["arm"]][r["index"]] = r
    base = by[arms[0]]
    for arm in arms:
        games = by[arm]
        n = len(games)
        if not n:
            lines.append(f"{arm}: no game")
            continue
        f = {i: g["teams"][FOCUS] for i, g in games.items()}
        dnq = sum(v["stores"] == 0 for v in f.values())
        one = sum(v["stores"] == 1 for v in f.values())
        lo0, hi0 = _wilson(dnq, n)
        lo1, hi1 = _wilson(one, n)
        cust, cust_ci = _ci([v["customers"] for v in f.values()])
        paid, _ = _ci([v["paid"] for v in f.values()])
        line = (f"{arm:24s} n={n:3d} DNQ {dnq:3d} ({100 * dnq / n:4.1f}% [{100 * lo0:.1f}, {100 * hi0:.1f}])  "
                f"one store {one:3d} ({100 * one / n:4.1f}% [{100 * lo1:.1f}, {100 * hi1:.1f}])  "
                f"customers {cust:5.0f} ± {cust_ci:3.0f}  paid {paid:6.0f}")
        if arm != arms[0]:
            common = sorted(set(games) & set(base))
            d, dci = _ci([f[i]["customers"] - base[i]["teams"][FOCUS]["customers"] for i in common])
            lost = sum(f[i]["stores"] < base[i]["teams"][FOCUS]["stores"] for i in common)
            gained = sum(f[i]["stores"] > base[i]["teams"][FOCUS]["stores"] for i in common)
            line += f"  paired customers {d:+.0f} ± {dci:.0f}, stores fewer/more {lost}/{gained}"
        lines.append(line)
        # Stores that closed with no bid at all while the focus held one store and had a slot free.
        passed = [[r for r in g["rounds"] if r.get("focus_held") == 1 and r["outcome"] == "NO_BIDS"]
                  for g in games.values() if g["teams"][FOCUS]["stores"] == 1]
        if passed:
            flat = [r["potential"] for rs in passed for r in rs]
            lines.append(f"    one-store games: {statistics.fmean(len(rs) for rs in passed):.1f} stores closed unbid while the "
                         f"focus held one (potential {statistics.fmean(flat) if flat else 0:.0f} customers each); "
                         f"focus bids lost with one store {statistics.fmean(sum(1 for r in g['rounds'] if r.get('focus_held') == 1 and r['focus_bid'] and r['winner'] != FOCUS) for g in games.values() if g['teams'][FOCUS]['stores'] == 1):.1f}")
        hostile: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for g in games.values():
            for t, v in g["teams"].items():
                if t.startswith(HOSTILE_PREFIX):
                    hostile[v["entry"]].append(v)
        for entry, vs in sorted(hostile.items()):
            counters: dict[str, float] = defaultdict(float)
            for v in vs:
                for k, x in v["counters"].items():
                    counters[k] += x / len(vs)
            lines.append(f"    {entry:22s} stores {statistics.fmean(v['stores'] for v in vs):.2f} "
                         f"customers {statistics.fmean(v['customers'] for v in vs):5.0f} "
                         f"paid {statistics.fmean(v['paid'] for v in vs):6.0f} "
                         f"cash {statistics.fmean(v['cash'] for v in vs):6.0f} "
                         + " ".join(f"{k} {x:.1f}" for k, x in sorted(counters.items())))
        errs = sum(sum(g["errors"].values()) for g in games.values())
        if errs:
            lines.append(f"    agent errors in the auction: {errs}")
        refused: dict[str, int] = defaultdict(int)
        for g in games.values():
            for t, k in g.get("refused", {}).items():
                if t == FOCUS or t.startswith(HOSTILE_PREFIX):
                    refused[t] += k
        if refused:
            lines.append("    bids refused by the auction (same-slice races included): "
                         + ", ".join(f"{t} {k / n:.2f}/auction" for t, k in sorted(refused.items())))
    return "\n".join(lines)


def _ci(values: list[float]) -> tuple[float, float]:
    if not values:
        return float("nan"), float("nan")
    mean = statistics.fmean(values)
    return mean, (1.96 * statistics.stdev(values) / len(values) ** 0.5 if len(values) > 1 else float("nan"))


def _mean(values: list[Any]) -> float | None:
    clean = [float(v) for v in values if v is not None]
    return statistics.fmean(clean) if clean else None


def _fmt(value: float | None, spec: str = ".2f") -> str:
    return "-" if value is None else format(value, spec)


MECH_COLUMNS = (
    ("stores", lambda m: len(m["stores"]), ".2f"),
    ("paid", lambda m: m["paid"], ".0f"),
    ("cust", lambda m: m["customers"], ".0f"),
    ("paid/cust", lambda m: m["paid_per_customer"], ".0f"),
    ("bids", lambda m: m["bids"], ".1f"),
    ("lost", lambda m: m["lost"], ".1f"),
    ("lostH", lambda m: m["lost_to_hostile"], ".1f"),
    ("nearH", lambda m: m.get("hostile_neighbours"), ".2f"),
    ("unit cost", lambda m: m["unit_cost"], ".2f"),
    ("cheap%", lambda m: None if m["cheap_share"] is None else 100 * m["cheap_share"], ".0f"),
    ("qcancel", lambda m: m["queued_cancels"], ".1f"),
    ("qloss", lambda m: m["queued_cancel_loss"], ".0f"),
    ("late", lambda m: m["late_ticks"], ".1f"),
    ("len", lambda m: m["mean_offer_len"], ".1f"),
    ("price", lambda m: m["price"], ".1f"),
    ("zone", lambda m: m["rival_price"], ".1f"),
    ("fulfil", lambda m: m["fulfilment"], ".3f"),
    ("short%", lambda m: None if m["short_share"] is None else 100 * m["short_share"], ".1f"),
    ("closed%", lambda m: None if m["closed_share"] is None else 100 * m["closed_share"], ".1f"),
    ("profit/cust", lambda m: m["profit_per_customer"], ".0f"),
)


def summarize(records: list[dict[str, Any]], arms: list[str]) -> dict[str, Any]:
    by: dict[str, dict[int, dict[str, Any]]] = {a: {} for a in arms}
    failed = []
    for r in records:
        if r.get("error"):
            failed.append(r)
        else:
            by[r["arm"]][r["index"]] = r
    out: dict[str, Any] = {"failed": [f"{r['arm']}#{r['index']}: {r['error']}" for r in failed], "arms": {}}
    base = arms[0]
    for arm in arms:
        games = by[arm]
        focus_rows = {i: next(row for row in g["rows"] if row["team"] == FOCUS) for i, g in games.items()}
        n = len(focus_rows)
        entry: dict[str, Any] = {"games": n}
        if not n:
            out["arms"][arm] = entry
            continue
        fr = list(focus_rows.values())
        entry["focus"] = {
            "rank": _ci([r["rank"] for r in fr]),
            "score": _ci([r["score"] for r in fr]),
            "win": sum(r["rank"] == 1 for r in fr) / n,
            "top3": sum(r["rank"] <= 3 for r in fr) / n,
            "top7": sum(r["rank"] <= 7 for r in fr) / n,
            "dnq": sum(bool(r["dnq"]) for r in fr) / n,
            "one_store": sum(r["stores"] == 1 for r in fr) / n,
            "rejected": sum(r["rejected"] for r in fr),
            "errors": sum(r["errors"] for r in fr),
            "worst_rank": max(r["rank"] for r in fr),
            "worst_score": min(r["score"] for r in fr),
        }
        if arm != base:
            common = sorted(set(focus_rows) & set(by[base]))
            base_rows = {i: next(row for row in by[base][i]["rows"] if row["team"] == FOCUS) for i in common}
            entry["paired"] = {
                "games": len(common),
                "rank": _ci([focus_rows[i]["rank"] - base_rows[i]["rank"] for i in common]),
                "score_ratio": _ci([focus_rows[i]["score"] / base_rows[i]["score"] - 1 for i in common
                                    if base_rows[i]["score"]]),
                "score": _ci([focus_rows[i]["score"] - base_rows[i]["score"] for i in common]),
                "worse": sum(focus_rows[i]["score"] < base_rows[i]["score"] for i in common),
                "better": sum(focus_rows[i]["score"] > base_rows[i]["score"] for i in common),
            }
        # Every entry of the line-up: mean rank and score, and how often it ends above the focus.
        entries: dict[str, list[dict[str, Any]]] = defaultdict(list)
        above: dict[str, int] = defaultdict(int)
        seats: dict[str, int] = defaultdict(int)
        for i, g in games.items():
            mine = focus_rows[i]["rank"]
            for row in g["rows"]:
                name = row["entry"].split(" #")[0]  # copies of one hostile opponent are pooled
                entries[name].append(row)
                seats[name] += 1
                above[name] += row["rank"] < mine
        entry["entries"] = sorted(
            ({"entry": e, "seats": seats[e] / n, "rank": statistics.fmean(r["rank"] for r in rows),
              "score": statistics.fmean(r["score"] for r in rows), "dnq": sum(bool(r["dnq"]) for r in rows) / len(rows),
              "above_focus": above[e] / seats[e], "rejected": sum(r["rejected"] for r in rows),
              "errors": sum(r["errors"] for r in rows), "paid": statistics.fmean(r["paid"] for r in rows),
              "stores": statistics.fmean(r["stores"] for r in rows)}
             for e, rows in entries.items()), key=lambda e: e["rank"])
        # What the attack cost the attackers: each hostile seat against the same seat in the base line-up.
        if arm != base:
            cost: dict[str, list[tuple[float, float, float]]] = defaultdict(list)
            for i, g in games.items():
                if i not in by[base]:
                    continue
                base_seat = {row["seat"]: row for row in by[base][i]["rows"]}
                for row in g["rows"]:
                    other = base_seat.get(row["seat"])
                    if not row["team"].startswith(HOSTILE_PREFIX) or other is None:
                        continue
                    cost[row["entry"].split(" #")[0]].append(
                        (row["rank"] - other["rank"], row["score"] - other["score"],
                         row["score"] / other["score"] - 1 if other["score"] else float("nan")))
            entry["seat_cost"] = {
                name: {"n": len(v), "rank": _ci([x[0] for x in v]), "score": _ci([x[1] for x in v]),
                       "score_ratio": _ci([x[2] for x in v if x[2] == x[2]])}
                for name, v in cost.items()
            }
        # Mechanism numbers: the focus, and the hostile teams pooled by entry.
        groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for g in games.values():
            entry_of = {row["team"]: row["entry"] for row in g["rows"]}
            for team, m in g["mech"].items():
                groups[FOCUS if team == FOCUS else entry_of.get(team, team).split(" #")[0]].append(m)
        entry["mech"] = {
            name: {
                **{col: _mean([fn(m) for m in ms]) for col, fn, _ in MECH_COLUMNS},
                "ratings": {str(t): _mean([m["ratings"].get(t) for m in ms])
                            for t in sorted({k for m in ms for k in m["ratings"]})},
                "scores": {str(t): _mean([m["scores"].get(t) for m in ms])
                           for t in sorted({k for m in ms for k in m["scores"]})},
                "counters": {k: statistics.fmean(m.get("counters", {}).get(k, 0) for m in ms)
                             for k in sorted({k for m in ms for k in m.get("counters", {})})},
            }
            for name, ms in groups.items()
        }
        out["arms"][arm] = entry
    return out


def render(title: str, s: dict[str, Any], arms: list[str]) -> str:
    lines = [f"## {title}"]
    for msg in s["failed"][:3]:
        lines.append(f"EȘUAT {msg}")
    lines.append(f"{'line-up':28s} {'n':>3s} {'loc':>13s} {'scor':>10s} {'loc1':>5s} {'top3':>5s} {'top7':>5s} "
                 f"{'DNQ':>4s} {'1mag':>5s} {'cel mai slab':>12s} | pereche față de {arms[0]}: loc, scor, mai slab/mai bun")
    for arm in arms:
        e = s["arms"][arm]
        if not e.get("games"):
            lines.append(f"{arm:28s} niciun joc")
            continue
        f = e["focus"]
        line = (f"{arm:28s} {e['games']:3d} {f['rank'][0]:6.2f} ± {f['rank'][1]:4.2f} {f['score'][0]:10.0f} "
                f"{100 * f['win']:4.0f}% {100 * f['top3']:4.0f}% {100 * f['top7']:4.0f}% {100 * f['dnq']:3.0f}% "
                f"{100 * f['one_store']:4.0f}% {f['worst_rank']:3d}/{f['worst_score']:8d}")
        if "paired" in e:
            p = e["paired"]
            line += (f" | {p['rank'][0]:+5.2f} ± {p['rank'][1]:4.2f}, {100 * p['score_ratio'][0]:+6.1f}% ± "
                     f"{100 * p['score_ratio'][1]:4.1f}%, {p['worse']}/{p['better']}")
        if f["rejected"] or f["errors"]:
            line += f"  [focus: respinse {f['rejected']}, erori {f['errors']}]"
        lines.append(line)
    for arm in arms:
        e = s["arms"][arm]
        if not e.get("games"):
            continue
        lines.append(f"\n### {arm}: mecanisme (medii pe joc)")
        lines.append(f"{'echipă':26s} " + " ".join(f"{col:>9s}" for col, _, _ in MECH_COLUMNS))
        for name, m in e["mech"].items():
            lines.append(f"{name:26s} " + " ".join(f"{_fmt(m[col], spec):>9s}" for col, _, spec in MECH_COLUMNS))
        for name, m in e["mech"].items():
            lines.append(f"  rating {name}: " + ", ".join(f"t{t} {_fmt(v)}" for t, v in m["ratings"].items()))
            lines.append(f"  scor   {name}: " + ", ".join(f"t{t} {_fmt(v, '.0f')}" for t, v in m["scores"].items()))
            if m.get("counters"):
                lines.append(f"  contoare {name}: " + ", ".join(f"{k} {v:.1f}" for k, v in m["counters"].items()))
        for name, c in e.get("seat_cost", {}).items():
            lines.append(f"  locul lui {name} față de rivalul obișnuit din același loc ({c['n']} locuri): "
                         f"loc {c['rank'][0]:+.2f} ± {c['rank'][1]:.2f}, scor {c['score'][0]:+.0f} ± {c['score'][1]:.0f} "
                         f"({100 * c['score_ratio'][0]:+.1f}% ± {100 * c['score_ratio'][1]:.1f}%)")
        lines.append(f"### {arm}: clasament pe intrări (loc mediu, scor, DNQ, cât de des peste focus)")
        for row in e["entries"]:
            flag = f"  [respinse {row['rejected']}, erori {row['errors']}]" if row["rejected"] or row["errors"] else ""
            lines.append(f"  {row['entry']:28s} x{row['seats']:.0f} loc {row['rank']:5.2f} scor {row['score']:9.0f} "
                         f"DNQ {100 * row['dnq']:3.0f}% peste focus {100 * row['above_focus']:3.0f}% "
                         f"plătit {100 * row['paid']:3.0f}% magazine {row['stores']:.2f}{flag}")
    return "\n".join(lines)


def run(focus: dict[str, Any], arms: list[str], params: dict[str, Any], games: int, seed: str,
        workers: int, track: list[str], auction_only: bool = False) -> list[dict[str, Any]]:
    strategy = dict(base_settings().strategy)
    validate_spec(focus, strategy)
    jobs = []
    for arm in arms:
        for spec in FIELDS[arm]:
            validate_spec(spec, strategy)
        seats = expand_roster([{**focus, "label": FOCUS}, *FIELDS[arm]])
        for i in range(games):
            jobs.append({"index": i, "arm": arm, "seed": f"{seed}/g{i}", "seats": seats, "params": params,
                         "track": track, "auction_only": auction_only})
    with ProcessPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(play_probe, jobs))


def main() -> int:
    ap = argparse.ArgumentParser(description="Sonda echipei roșii: aceleași jocuri cu și fără atacatori")
    ap.add_argument("--focus", default='{"kind": "spicebot", "strategy": "enhanced_v3"}')
    ap.add_argument("--base", default="arena20", choices=sorted(FIELDS))
    ap.add_argument("--hostile", default="", help="line-up-uri ostile, separate prin virgulă")
    ap.add_argument("--map", default="sunday40", choices=("generated", "default", *SAVED_MAPS))
    ap.add_argument("--auction", default="seq", choices=sorted(AUCTIONS))
    ap.add_argument("--ticks", type=int, default=300)
    ap.add_argument("--games", type=int, default=12)
    ap.add_argument("--param", action="append", default=[], help="alt parametru de joc, cheie=valoare (JSON)")
    ap.add_argument("--track", default="", help="alte echipe urmărite, separate prin virgulă")
    ap.add_argument("--seed", default="redteam-dev")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--out", default=None)
    ap.add_argument("--auction-only", action="store_true",
                    help="joacă doar licitația (aceeași ca în jocul întreg): rata DNQ / un magazin, pe sute de licitații")
    args = ap.parse_args()
    arms = [args.base, *[a for a in args.hostile.split(",") if a]]
    for arm in arms:
        if arm not in FIELDS:
            raise SystemExit(f"line-up necunoscut: {arm}")
    extra = {}
    for item in args.param:
        key, _, value = item.partition("=")
        try:
            extra[key] = json.loads(value)
        except ValueError:
            extra[key] = value
    params = merged_params({"map": args.map, "playingTicks": args.ticks, "auctionStrategy": AUCTIONS[args.auction],
                            "announceLength": False, "auctionRoundDurationSeconds": 2, **extra})
    started = time.time()
    records = run(json.loads(args.focus), arms, params, args.games,
                  f"{args.seed}/{args.map}/{args.auction}/{args.ticks}", args.workers,
                  [t for t in args.track.split(",") if t], auction_only=args.auction_only)
    title = (f"{args.map}, {args.auction}, {args.ticks} tick-uri, sămânța {args.seed}, {args.games} jocuri, "
             f"focus {dumps(json.loads(args.focus))}")
    out = Path(args.out) if args.out else VAR / "redteam" / f"probe-{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    # The records first: a failure while rendering must not lose the games.
    out.write_text(dumps({"args": vars(args), "records": records}), encoding="utf-8")
    if args.auction_only:
        print(render_auctions(title + ", doar licitația", records, arms))
    else:
        summary = summarize(records, arms)
        out.write_text(dumps({"args": vars(args), "summary": summary, "records": records}), encoding="utf-8")
        print(render(title, summary, arms))
    print(f"({time.time() - started:.0f} s)")
    print(f"detalii: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
