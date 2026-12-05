"""X-ray of a live match: rebuild every team's game, tick by tick, from the official server's log.

The organizers' server logs every committed action (bids, awards, contracts, cancellations, each
tick's totals) and, at DEBUG, every price change, in the order they took the game lock. That is
the complete input of the game. This module parses one game's slice of that log and replays it
through our validated rules engine (``spicebot.rules.engine``), which gives, for every store of
every team and every tick: price, stock, deliveries, overflow, customers, willing demand, sales,
revenue and rating; and for every team its cash flows.

Nothing is estimated. The replay is checked against the server twice: each tick's totals
(delivered, activated, expired, sold, revenue) and the final standings (score, balance, revenue,
inventory and contract value of every team). A replay that disagrees is reported as such and its
numbers are not used for conclusions.

The bot is not involved: no bot code is changed and nothing is read from a bot's process.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from spicebot.rules.engine import ACTIVE, QUEUED, RuleViolation, Store, Supplier, World, Zone
from spicebot.rules.formulas import GameParams, demand_fraction, jround, reservation_price
from spicebot.strategy.forecast import best_price, peak_profit_per_customer

# --------------------------------------------------------------------------- the server log

_LINE = re.compile(
    r"^(\d\d):(\d\d):(\d\d)\.(\d{3}) \[game=(.*?) tick=(.*?) team=(.*?) request=(.*?)\] +(\w+) +(\S+) - (.*)$"
)
_TEAM = re.compile(r"^team created: id=(\d+) name=(.*)$")
_GAME = re.compile(r"^game created: id=(\d+) name=(\S+) map=(.*) ticks=(\d+) teams=(\d+)$")
_AUCTION_START = re.compile(r"^game auction started: id=(\d+) ")
_OPENED = re.compile(r"^auction round (\d+) opened(?: \([^)]*\))?: store=(.*)$")
_BID = re.compile(r"^bid placed: round=(\d+) amount=(\d+) store=(.*)$")
_AWARD = re.compile(r"^auction round (\d+): awarded to team (\d+) for (\d+) \((\w+)\)$")
_CLOSING = re.compile(r"^auction round (\d+) closing: store=(.*) winner=(.*) bid=(\d+)$")
_PLAYING = re.compile(r"^all auction rounds closed")
_PRICE = re.compile(r"^price set: store=(\d+) sku=\S+ price=(\d+)$")
_SUBMIT = re.compile(r"^contract submitted: id=(\d+) store=(\d+) supplier=(\d+) qty=(\d+) price=(\d+) dur=(\d+)$")
_CANCEL = re.compile(r"^contract cancelled: id=(\d+) store=(\d+) supplier=(\d+)$")
_TICK = re.compile(r"^tick=(\d+) deliveredUnits=(\d+) activated=(\d+) expired=(\d+) sold=(\d+) revenue=(\d+)$")
_END = re.compile(r"^game (?:finish persisted|cancelled): id=(\d+)")

#: The server flag that makes price changes visible in its log (PricingService logs them at DEBUG).
PRICE_LOG_FLAG = "--logging.level.com.hackathon.retail.service.PricingService=DEBUG"


@dataclass(slots=True)
class LogEvent:
    ms: int  # milliseconds since midnight, server clock
    team: str
    kind: str
    data: tuple[Any, ...]


def read_game_log(path: Path, game_id: int) -> tuple[list[LogEvent], dict[int, str]]:
    """Events of one game, in log order, and the server's team id -> name table.

    A server plays one game at a time, so a game's events are the lines between its
    ``game created`` line and its ``game finish persisted`` (or ``cancelled``) line.
    """
    events: list[LogEvent] = []
    team_names: dict[int, str] = {}
    inside = False
    with path.open(encoding="utf-8", errors="replace") as fh:
        for raw in fh:
            m = _LINE.match(raw.rstrip("\n"))
            if m is None:
                continue
            hh, mm, ss, mmm, _game, _tick, team, _req, _level, _logger, msg = m.groups()
            ms = ((int(hh) * 60 + int(mm)) * 60 + int(ss)) * 1000 + int(mmm)
            t = _TEAM.match(msg)
            if t:
                team_names[int(t.group(1))] = t.group(2)
                continue
            g = _GAME.match(msg)
            if g:
                inside = int(g.group(1)) == game_id
                if inside:
                    events.append(LogEvent(ms, team, "game", (int(g.group(4)), int(g.group(5)))))
                continue
            if not inside:
                continue
            e = _END.match(msg)
            if e:
                if int(e.group(1)) == game_id:
                    events.append(LogEvent(ms, team, "end", ()))
                    break
                continue
            for kind, rx in (
                ("tick", _TICK), ("price", _PRICE), ("submit", _SUBMIT), ("cancel", _CANCEL), ("bid", _BID),
                ("award", _AWARD), ("closing", _CLOSING), ("opened", _OPENED),
            ):
                x = rx.match(msg)
                if x:
                    events.append(LogEvent(ms, team, kind, tuple(int(v) if v.isdigit() else v for v in x.groups())))
                    break
            else:
                if _AUCTION_START.match(msg):
                    events.append(LogEvent(ms, team, "auction_start", ()))
                elif _PLAYING.match(msg):
                    events.append(LogEvent(ms, team, "playing", ()))
    return events, team_names


# --------------------------------------------------------------------------- the replay


@dataclass(slots=True)
class StoreTrack:
    """One owned store through the game; every list has one entry per tick (index = tick - 1)."""

    store_id: int
    name: str
    owner: str
    capacity: int
    zone_ids: tuple[int, ...]
    paid: int = 0
    round_no: int = 0
    price: list[int] = field(default_factory=list)       # price in force when the tick's shopping ran
    stock: list[int] = field(default_factory=list)       # on the shelf after the tick
    delivered: list[int] = field(default_factory=list)
    wasted: list[int] = field(default_factory=list)      # contracted units that found the shelf full
    customers: list[int] = field(default_factory=list)   # all served zones together
    pool: list[int] = field(default_factory=list)        # units those customers buy at price zero
    pools: list[tuple[int, ...]] = field(default_factory=list)
    willing: list[int] = field(default_factory=list)
    sold: list[int] = field(default_factory=list)
    revenue: list[int] = field(default_factory=list)
    rating: list[float] = field(default_factory=list)    # after the tick
    d_fulfil: list[float] = field(default_factory=list)
    d_price: list[float] = field(default_factory=list)
    contract_out: int = 0   # cash paid for this store's contracts
    refunds: int = 0        # cash returned by cancelling them
    end_refund_value: int = 0
    end_stock: int = 0


@dataclass(slots=True)
class TeamLedger:
    team: str
    paid_auction: int = 0
    contract_out: int = 0
    refunds: int = 0
    contracts: int = 0
    cancels: int = 0
    queued_expired: int = 0      # contracts that ran out in a supplier's queue: paid, nothing delivered
    queued_expired_cost: int = 0
    balance: list[int] = field(default_factory=list)  # after each tick
    score: list[int] = field(default_factory=list)


@dataclass(slots=True)
class RoundTrack:
    round_id: int
    store: str
    store_id: int | None
    order: int
    bids: list[tuple[int, str, int]] = field(default_factory=list)  # (ms, team, amount), accepted only
    winner: str | None = None
    price: int = 0
    outcome: str = "NO_BIDS"
    closed_ms: int = 0
    opened_ms: int = 0


@dataclass(slots=True)
class Replay:
    game_id: int
    params: GameParams
    playing_ticks: int
    starting_balance: int
    teams: list[str]
    world: World
    stores: dict[int, StoreTrack]
    ledgers: dict[str, TeamLedger]
    rounds: list[RoundTrack]
    zone_population: dict[int, int]
    zone_stores: dict[int, tuple[int, ...]]
    store_zones: dict[int, tuple[int, ...]]
    store_names: dict[int, str]
    ticks: int = 0
    tick_ms: list[int] = field(default_factory=list)   # server clock of each tick's commit
    mismatches: list[str] = field(default_factory=list)
    checked_ticks: int = 0
    verified: bool = False
    verdict: str = ""
    final: dict[str, dict[str, int]] = field(default_factory=dict)  # replayed end state per team

    @property
    def wholesale_mean(self) -> float:
        return self.world.wholesale_mean

    @property
    def cheapest(self) -> int:
        return self.world.cheapest_supplier_price


def build_world(snapshot: dict[str, Any], params: GameParams, playing_ticks: int, teams: list[str],
                starting_balance: int) -> World:
    """The world the server started the game with, from a snapshot taken during the game."""
    stores = [Store(int(s["id"]), s["name"], int(s["capacity"]), None, params.initial_rating) for s in snapshot["stores"]]
    zones = [Zone(int(z["id"]), z["name"], int(z["population"]), tuple(int(i) for i in z["storeIds"])) for z in snapshot["zones"]]
    suppliers = [Supplier(int(s["id"]), s["name"], int(s["price"]), int(s["capacity"])) for s in snapshot["suppliers"]]
    return World(params, playing_ticks=playing_ticks, zones=zones, stores=stores, suppliers=suppliers,
                 balances=dict.fromkeys(teams, starting_balance))


def replay_game(
    events: list[LogEvent],
    team_names: dict[int, str],
    snapshot: dict[str, Any],
    params: GameParams,
    *,
    game_id: int,
    playing_ticks: int,
    starting_balance: int,
    teams: list[str],
    standings: list[dict[str, Any]] | None = None,
) -> Replay:
    """Replay one game. ``standings`` (the server's final rows: team, score, balance, revenue,
    inventory, refunds) is what the replay is verified against."""
    world = build_world(snapshot, params, playing_ticks, teams, starting_balance)
    name_to_id = {s.name: s.id for s in world.stores.values()}
    store_zones: dict[int, list[int]] = defaultdict(list)
    for z in world.zones:
        for sid in z.store_ids:
            store_zones[sid].append(z.id)
    rep = Replay(
        game_id=game_id, params=params, playing_ticks=playing_ticks, starting_balance=starting_balance,
        teams=list(teams), world=world, stores={}, ledgers={t: TeamLedger(t) for t in teams}, rounds=[],
        zone_population={z.id: z.population for z in world.zones},
        zone_stores={z.id: tuple(z.store_ids) for z in world.zones},
        store_zones={sid: tuple(sorted(zs)) for sid, zs in store_zones.items()},
        store_names={s.id: s.name for s in world.stores.values()},
    )
    rounds: dict[int, RoundTrack] = {}
    contract_ids: dict[int, int] = {}       # server contract id -> replay contract id
    contract_store: dict[int, int] = {}     # replay contract id -> store id
    pending_prices: dict[int, int] = {}     # a price logged before its store's award was seen
    last_open_ms = 0
    known = set(teams)

    def round_for(rid: int, store: str, ms: int) -> RoundTrack:
        r = rounds.get(rid)
        if r is None:
            r = rounds[rid] = RoundTrack(rid, store, name_to_id.get(store), len(rounds) + 1, opened_ms=last_open_ms or ms)
        return r

    def note(msg: str) -> None:
        if len(rep.mismatches) < 40:
            rep.mismatches.append(msg)

    for ev in events:
        if ev.kind == "auction_start":
            last_open_ms = ev.ms
        elif ev.kind == "opened":
            rid, store = ev.data
            last_open_ms = ev.ms
            round_for(rid, store, ev.ms).opened_ms = ev.ms
        elif ev.kind == "bid":
            rid, amount, store = ev.data
            round_for(rid, store, ev.ms).bids.append((ev.ms, ev.team, amount))
        elif ev.kind == "closing":
            rid, store, _leader, _bid = ev.data
            r = round_for(rid, store, ev.ms)
            r.closed_ms = ev.ms
            last_open_ms = ev.ms
        elif ev.kind == "award":
            rid, team_id, amount, outcome = ev.data
            team = team_names.get(team_id)
            r = rounds.get(rid)
            if team is None or team not in known or r is None or r.store_id is None:
                note(f"award of round {rid} to team {team_id} could not be placed")
                continue
            r.winner, r.price, r.outcome = team, amount, outcome
            store = world.stores[r.store_id]
            store.owner = team
            world.balance[team] -= amount
            rep.ledgers[team].paid_auction += amount
            rep.stores[store.id] = StoreTrack(store.id, store.name, team, store.capacity, rep.store_zones.get(store.id, ()),
                                              paid=amount, round_no=r.order)
            if store.id in pending_prices:
                store.price = pending_prices.pop(store.id)
        elif ev.kind == "price":
            sid, price = ev.data
            store = world.stores.get(sid)
            if store is None:
                note(f"price for unknown store {sid}")
            elif store.owner is None:
                pending_prices[sid] = price
            else:
                store.price = price
        elif ev.kind == "submit":
            cid, sid, sup, qty, price, dur = ev.data
            try:
                c = world.submit_contract(ev.team, sup, sid, qty, price, dur)
            except (RuleViolation, KeyError) as exc:
                note(f"tick {world.tick}: contract {cid} of {ev.team} rejected by the replay: {exc}")
                continue
            contract_ids[cid] = c.id
            contract_store[c.id] = sid
            led = rep.ledgers[ev.team]
            led.contract_out += c.price * c.qty * c.duration
            led.contracts += 1
            if sid in rep.stores:
                rep.stores[sid].contract_out += c.price * c.qty * c.duration
        elif ev.kind == "cancel":
            cid, sid, _sup = ev.data
            mine = contract_ids.get(cid)
            if mine is None:
                note(f"tick {world.tick}: cancellation of unknown contract {cid}")
                continue
            try:
                refund = world.cancel_contract(ev.team, mine)
            except (RuleViolation, KeyError) as exc:
                note(f"tick {world.tick}: cancellation of contract {cid} rejected by the replay: {exc}")
                continue
            led = rep.ledgers[ev.team]
            led.refunds += refund
            led.cancels += 1
            if sid in rep.stores:
                rep.stores[sid].refunds += refund
        elif ev.kind == "tick":
            n, delivered, activated, expired, sold, revenue = ev.data
            if world.finished:
                note(f"tick {n} logged after the replay finished")
                continue
            before = {c.id: c.status for c in world.contracts.values() if c.status == QUEUED}
            prices = {sid: (world.stores[sid].price or 0) for sid in rep.stores}
            report = world.step()
            rep.ticks = world.tick
            rep.tick_ms.append(ev.ms)
            for cid_, status in before.items():
                c = world.contracts[cid_]
                if status == QUEUED and c.status == "EXPIRED":
                    led = rep.ledgers[c.team]
                    led.queued_expired += 1
                    led.queued_expired_cost += c.price * c.qty * c.duration
            got = (
                sum(st.delivered for st in report.stores.values()),
                len(report.activated),
                len(report.expired),
                sum(st.sold for st in report.stores.values()),
                sum(st.revenue for st in report.stores.values()),
            )
            want = (delivered, activated, expired, sold, revenue)
            rep.checked_ticks += 1
            if n != world.tick or got != want:
                note(f"tick {n}: server (delivered, activated, expired, sold, revenue)={want}, replay={got}")
            for sid, track in rep.stores.items():
                st = report.stores.get(sid)
                store = world.stores[sid]
                track.price.append(prices[sid])
                track.stock.append(store.stock or 0)
                track.rating.append(store.rating)
                if st is None:
                    for series in (track.delivered, track.wasted, track.customers, track.pool, track.willing, track.sold, track.revenue):
                        series.append(0)
                    track.pools.append(())
                    track.d_fulfil.append(0.0)
                    track.d_price.append(0.0)
                    continue
                track.delivered.append(st.delivered)
                track.wasted.append(st.wasted)
                track.customers.append(sum(st.customers))
                track.pool.append(sum(st.pools))
                track.pools.append(tuple(st.pools))
                track.willing.append(st.willing)
                track.sold.append(st.sold)
                track.revenue.append(st.revenue)
                track.d_fulfil.append(st.fulfillment_delta)
                track.d_price.append(st.price_delta)
            for team, led in rep.ledgers.items():
                led.balance.append(world.balance[team])
                led.score.append(world.score(team))

    rep.rounds = sorted(rounds.values(), key=lambda r: r.order)
    # End state: what the score is made of.
    for c in world.contracts.values():
        if c.status in (QUEUED, ACTIVE):
            sid = contract_store.get(c.id)
            if sid in rep.stores:
                rep.stores[sid].end_refund_value += world.refund_value(c)
    for sid, track in rep.stores.items():
        track.end_stock = world.stores[sid].stock or 0
    for team in teams:
        inventory = sum((s.stock or 0) for s in world.stores.values() if s.owner == team) * world.cheapest_supplier_price
        refund_value = sum(world.refund_value(c) for c in world.contracts.values() if c.team == team and c.live)
        rep.final[team] = {
            "score": world.score(team), "balance": world.balance[team], "revenue": world.revenue[team],
            "inventory": inventory, "refunds": refund_value,
        }
    _verify(rep, standings)
    return rep


def _verify(rep: Replay, standings: list[dict[str, Any]] | None) -> None:
    problems = list(rep.mismatches)
    if rep.ticks != rep.playing_ticks:
        problems.append(f"replayed {rep.ticks} ticks of {rep.playing_ticks}")
    compared = 0
    for row in standings or []:
        mine = rep.final.get(row.get("team"))
        if mine is None:
            continue
        compared += 1
        for key in ("score", "balance", "revenue", "inventory", "refunds"):
            if row.get(key) is not None and int(row[key]) != mine[key]:
                problems.append(f"{row['team']}: server {key}={row[key]}, replay {mine[key]}")
    if standings is not None and compared != len(rep.teams):
        problems.append(f"final standings cover {compared} of {len(rep.teams)} teams")
    rep.mismatches = problems[:40]
    rep.verified = not problems and standings is not None
    if rep.verified:
        rep.verdict = f"exact: {rep.checked_ticks} ticks and {compared} final rows agree with the server"
    elif standings is None:
        rep.verdict = "not verified: no final standings from the server"
    else:
        rep.verdict = f"{len(problems)} differences from the server, first: {problems[0]}"


# --------------------------------------------------------------------------- what a team did


def _ratio(a: float, b: float) -> float | None:
    return a / b if b else None


def team_metrics(rep: Replay, team: str) -> dict[str, Any]:
    """Everything that explains one team's score, from the replay."""
    p = rep.params
    led = rep.ledgers[team]
    mine = [t for t in rep.stores.values() if t.owner == team]
    cheapest = rep.cheapest
    wholesale = rep.wholesale_mean
    reserve = reservation_price(p.demand_elasticity_k, wholesale)
    fin = rep.final[team]
    revenue = fin["revenue"]
    units = sum(sum(t.sold) for t in mine)
    delivered = sum(sum(t.delivered) for t in mine)
    wasted = sum(sum(t.wasted) for t in mine)
    willing = sum(sum(t.willing) for t in mine)
    customer_ticks = sum(sum(t.customers) for t in mine)
    pool_ticks = sum(sum(t.pool) for t in mine)
    # Supply: cash that stayed with suppliers, per unit that reached a shelf.
    net_supply = led.contract_out - led.refunds - fin["refunds"]
    operating = revenue - led.contract_out + led.refunds + fin["inventory"] + fin["refunds"]
    peak = peak_profit_per_customer(p, wholesale, float(cheapest))

    # Against the best one-tick price for the customers it actually had, at the cheapest list price.
    realised = optimum = price_loss = stock_loss = 0.0
    closed = short = empty = selling = 0
    first_sale = None
    for t in mine:
        for i in range(rep.ticks):
            pools = t.pools[i]
            if not pools:
                continue
            best = best_price(pools, stock=None, unit_cost=float(cheapest), params=p, wholesale_mean=wholesale,
                              max_price=max(1, int(reserve) + 1))
            if best is None:
                continue
            optimum += best[2]
            price, sold, want = t.price[i], t.sold[i], t.willing[i]
            realised += sold * (price - cheapest)
            if want == 0:
                closed += 1
                price_loss += best[2]
            else:
                # with enough stock it would have sold `want` at its own price
                price_loss += best[2] - want * (price - cheapest)
                stock_loss += (want - sold) * (price - cheapest)
                if sold < want * p.fulfillment_target:
                    short += 1
                if sold < want and t.stock[i] == 0:
                    empty += 1
            if sold > 0:
                selling += 1
                if first_sale is None or i + 1 < first_sale:
                    first_sale = i + 1
    store_ticks = len(mine) * rep.ticks
    stores = []
    for t in sorted(mine, key=lambda t: t.round_no):
        store_net = t.contract_out - t.refunds - t.end_refund_value
        store_profit = sum(t.revenue) - store_net + t.end_stock * cheapest
        stores.append({
            "store": t.name, "store_id": t.store_id, "paid": t.paid, "round": t.round_no, "capacity": t.capacity,
            "zones": list(t.zone_ids),
            "customers_first": t.customers[0] if t.customers else 0,
            "customers_last": t.customers[-1] if t.customers else 0,
            "customers_mean": (sum(t.customers) / len(t.customers)) if t.customers else 0.0,
            "rating_last": t.rating[-1] if t.rating else p.initial_rating,
            "revenue": sum(t.revenue), "units": sum(t.sold), "delivered": sum(t.delivered), "wasted": sum(t.wasted),
            "price_mean": _ratio(sum(t.revenue), sum(t.sold)),
            "profit": store_profit,
            "roi": _ratio(store_profit, t.paid),
            "rivals_in_zones": sorted({
                o.owner for z in t.zone_ids for sid in rep.zone_stores[z]
                if (o := rep.stores.get(sid)) is not None and o.owner != team
            }),
        })
    population = sum(rep.zone_population.values())
    return {
        "team": team,
        "score": fin["score"],
        "stores": len(mine),
        "paid_auction": led.paid_auction,
        "operating_profit": operating,
        "revenue": revenue,
        "units_sold": units,
        "price_mean": _ratio(revenue, units),
        "contract_out": led.contract_out,
        "refunds": led.refunds,
        "end_inventory_value": fin["inventory"],
        "end_contract_value": fin["refunds"],
        "end_stock_units": sum(t.end_stock for t in mine),
        "net_supply_cost": net_supply,
        "unit_cost_delivered": _ratio(net_supply, delivered),
        "unit_cost_sold": _ratio(net_supply - fin["inventory"], units),
        "delivered": delivered,
        "wasted": wasted,
        "waste_share": _ratio(wasted, delivered + wasted),
        "contracts": led.contracts,
        "cancels": led.cancels,
        "queued_expired": led.queued_expired,
        "queued_expired_cost": led.queued_expired_cost,
        "willing": willing,
        "fulfilment": _ratio(units, willing),
        "customer_ticks": customer_ticks,
        "customers_first": sum(t.customers[0] for t in mine if t.customers),
        "customers_last": sum(t.customers[-1] for t in mine if t.customers),
        "fair_customers": population / max(1, len(rep.teams)),
        "units_per_pool": _ratio(units, pool_ticks),
        "profit_per_customer_tick": _ratio(operating, customer_ticks),
        "peak_per_customer_tick": peak,
        "efficiency": _ratio(operating, customer_ticks * peak) if peak else None,
        "myopic_realised": realised,
        "myopic_optimum": optimum,
        "myopic_capture": _ratio(realised, optimum),
        "loss_price": price_loss,
        "loss_stock": stock_loss,
        "loss_supply_premium": net_supply - fin["inventory"] - units * cheapest,
        "closed_share": _ratio(closed, store_ticks),
        "short_share": _ratio(short, store_ticks),
        "empty_share": _ratio(empty, store_ticks),
        "selling_share": _ratio(selling, store_ticks),
        "first_sale_tick": first_sale,
        "rating_last_mean": (sum(t.rating[-1] for t in mine if t.rating) / len(mine)) if mine else None,
        "store_rows": stores,
    }


def auction_table(rep: Replay) -> list[dict[str, Any]]:
    """Every round of the auction with what the store later proved to be worth."""
    rows = []
    for r in rep.rounds:
        track = rep.stores.get(r.store_id) if r.store_id is not None else None
        duration = r.closed_ms - r.opened_ms
        profit = None
        if track is not None:
            net = track.contract_out - track.refunds - track.end_refund_value
            profit = sum(track.revenue) - net + track.end_stock * rep.cheapest
        zones = rep.store_zones.get(r.store_id, ()) if r.store_id is not None else ()
        rows.append({
            "order": r.order, "round_id": r.round_id, "store": r.store, "store_id": r.store_id,
            "winner": r.winner, "price": r.price, "outcome": r.outcome,
            "bids": len(r.bids), "bidders": len({b[1] for b in r.bids}),
            "second": sorted({b[2] for b in r.bids if b[1] != r.winner}, reverse=True)[:1] or None,
            "last_bid_before_close_ms": (r.closed_ms - max(b[0] for b in r.bids)) if r.bids and r.closed_ms else None,
            "duration_ms": duration if duration > 0 else None,
            "population": sum(rep.zone_population[z] for z in zones),
            "owned_in_zones": sum(1 for z in zones for sid in rep.zone_stores[z] if sid in rep.stores),
            "customers_first": track.customers[0] if track and track.customers else None,
            "profit": profit,
        })
    return rows


def zone_table(rep: Replay) -> list[dict[str, Any]]:
    """Each zone at the end of the game: who shares it, at what price and rating."""
    rows = []
    for zid, sids in rep.zone_stores.items():
        owned = [rep.stores[s] for s in sids if s in rep.stores]
        rows.append({
            "zone": zid, "population": rep.zone_population[zid], "stores": len(sids), "owned": len(owned),
            "owners": [
                {"team": t.owner, "store": t.name, "rating_last": t.rating[-1] if t.rating else None,
                 "price_mean": _ratio(sum(t.revenue), sum(t.sold)), "units": sum(t.sold)}
                for t in owned
            ],
        })
    return rows


def store_series(rep: Replay, team: str) -> list[dict[str, Any]]:
    """The tick-by-tick record of a team's stores (for the per-match drill-down)."""
    out = []
    for t in rep.stores.values():
        if t.owner != team:
            continue
        out.append({
            "store": t.name, "capacity": t.capacity, "paid": t.paid, "round": t.round_no,
            "price": t.price, "stock": t.stock, "delivered": t.delivered, "wasted": t.wasted,
            "customers": t.customers, "willing": t.willing, "sold": t.sold, "revenue": t.revenue,
            "rating": [round(x, 4) for x in t.rating],
        })
    return out


def hindsight_portfolio(
    store_zones: dict[Any, tuple[Any, ...]],
    zone_population: dict[Any, int],
    owner: dict[Any, str | None],
    price: dict[Any, int],
    team: str,
    budget: int,
    *,
    max_stores: int = 2,
    order: dict[Any, int] | None = None,
) -> dict[str, Any]:
    """The stores ``team`` could have ended the auction with, judged afterwards.

    Every round closed at a known price, so afterwards it is known what winning each store would
    have taken: one credit more than its winner paid, or the minimum bid for a store nobody bought.
    This finds the set of at most ``max_stores`` stores, affordable with ``budget``, that brings
    the most customers when everybody else owns what they ended up owning, and sets it beside what
    the team actually bought.

    It is an upper bound, not a plan: a rival we would have outbid keeps its cash and its slot and
    buys something else, and a bid in the open can be answered. It says how far the auction left
    the team from what the prices of that game allowed, and which stores made the difference.
    """
    in_zone: dict[Any, list[Any]] = defaultdict(list)
    for sid, zones in store_zones.items():
        for z in zones:
            in_zone[z].append(sid)

    def customers(chosen: tuple[Any, ...]) -> float:
        picked = set(chosen)
        total = 0.0
        for z in {z for sid in chosen for z in store_zones[sid]}:
            mine = sum(1 for sid in in_zone[z] if sid in picked)
            others = sum(1 for sid in in_zone[z] if sid not in picked and owner.get(sid) not in (None, team))
            total += zone_population[z] * mine / (others + mine)
        return total

    def cost(sid: Any) -> int:
        who = owner.get(sid)
        if who is None:
            return 1
        return price.get(sid, 0) if who == team else price.get(sid, 0) + 1

    actual = tuple(sid for sid, who in owner.items() if who == team)
    best: tuple[float, int, tuple[Any, ...]] = (0.0, 0, ())
    ids = list(store_zones)
    costs = {sid: cost(sid) for sid in ids}
    affordable = [sid for sid in ids if costs[sid] <= budget]
    candidates: list[tuple[Any, ...]] = [(sid,) for sid in affordable]
    if max_stores >= 2:
        for i, a in enumerate(affordable):
            for b in affordable[i + 1:]:
                if costs[a] + costs[b] <= budget:
                    candidates.append((a, b))
    for chosen in candidates:
        got, spent = customers(chosen), sum(costs[s] for s in chosen)
        if got > best[0] + 1e-9 or (abs(got - best[0]) <= 1e-9 and spent < best[1]):
            best = (got, spent, chosen)
    have = customers(actual) if actual else 0.0
    paid = sum(price.get(sid, 0) for sid in actual)
    worst_own = min((customers((sid,)) for sid in actual), default=0.0)
    dearest_own = max((price.get(sid, 0) for sid in actual), default=0)
    # Stores that alone would have brought at least as many customers as our weakest one, for
    # less than our dearest one cost: bought by somebody else cheaply, or by nobody.
    bargains = sorted(
        (
            {"store": sid, "customers": round(customers((sid,)), 1), "cost": costs[sid], "owner": owner.get(sid),
             "order": (order or {}).get(sid)}
            for sid in ids
            if owner.get(sid) != team and customers((sid,)) >= worst_own and costs[sid] < max(1, dearest_own)
        ),
        key=lambda b: (-b["customers"], b["cost"]),
    )[:8]
    return {
        "budget": budget,
        "actual": {"stores": list(actual), "customers": round(have, 1), "paid": paid},
        "best": {"stores": list(best[2]), "customers": round(best[0], 1), "cost": best[1],
                 "orders": [(order or {}).get(s) for s in best[2]]},
        "capture": (have / best[0]) if best[0] else None,
        "bargains": bargains,
    }


def replay_hindsight(rep: Replay, team: str, *, reserve_share: float = 0.05, max_stores: int = 2) -> dict[str, Any]:
    """:func:`hindsight_portfolio` for one team of a replayed game. ``reserve_share`` of the
    starting cash is kept for the first contracts (sales refill it within a few ticks)."""
    owner = {sid: (rep.stores[sid].owner if sid in rep.stores else None) for sid in rep.store_names}
    price = {sid: t.paid for sid, t in rep.stores.items()}
    order = {r.store_id: r.order for r in rep.rounds if r.store_id is not None}
    out = hindsight_portfolio(
        {sid: rep.store_zones.get(sid, ()) for sid in rep.store_names}, rep.zone_population, owner, price, team,
        int(rep.starting_balance * (1.0 - reserve_share)), max_stores=max_stores, order=order,
    )
    for key in ("actual", "best"):
        out[key]["stores"] = [rep.store_names[s] for s in out[key]["stores"]]
    for b in out["bargains"]:
        b["store"] = rep.store_names[b["store"]]
    return out


def compare(rep: Replay, a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    """Why team ``a`` (ours) ended ``gap`` credits away from team ``b`` (usually the winner).

    The score is start - auction + operating profit, and operating profit is customer-ticks x
    profit per customer-tick. So the gap splits exactly into three parts: what was paid for the
    stores, how many customers those stores brought (portfolio), and how much was earned from each
    customer (efficiency)."""
    gap = a["score"] - b["score"]
    auction = b["paid_auction"] - a["paid_auction"]
    ea = a["profit_per_customer_tick"] or 0.0
    eb = b["profit_per_customer_tick"] or 0.0
    portfolio = (a["customer_ticks"] - b["customer_ticks"]) * eb
    efficiency = a["customer_ticks"] * (ea - eb)
    return {
        "against": b["team"], "gap": gap, "auction": auction, "portfolio": portfolio, "efficiency": efficiency,
        "check": auction + portfolio + efficiency - gap,
    }


__all__ = [
    "PRICE_LOG_FLAG",
    "LogEvent",
    "Replay",
    "auction_table",
    "compare",
    "demand_fraction",
    "hindsight_portfolio",
    "jround",
    "read_game_log",
    "replay_game",
    "replay_hindsight",
    "store_series",
    "team_metrics",
    "zone_table",
]
