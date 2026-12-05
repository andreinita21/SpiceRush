"""The arena's lab: X-ray of a game from the server's log, the hindsight auction, the health gate.

The X-ray is checked here against a game played by the simulator's own engine: the game is written
out as the organizers' server would log it, read back and replayed, and the replay has to give the
same result. On real matches the same check runs against the server itself (arena/lab.py).
"""

from __future__ import annotations

import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # the arena package lives beside src/

from arena import lab, xray

from spicebot.rules.formulas import GameParams

PARAMS = GameParams(1.5, 3.0, 0.8, 0.02, 0.05, 0.05, 3.0, 0.5, 5.0, 20, 0.1)
SNAPSHOT = {
    "stores": [
        {"id": 1, "name": "North", "capacity": 300},
        {"id": 2, "name": "South", "capacity": 300},
        {"id": 3, "name": "Bridge", "capacity": 400},
        {"id": 4, "name": "Spare", "capacity": 200},
    ],
    "zones": [
        {"id": 1, "name": "Upper", "population": 300, "storeIds": [1, 3]},
        {"id": 2, "name": "Lower", "population": 200, "storeIds": [2, 3, 4]},
    ],
    "suppliers": [
        {"id": 1, "name": "Cheap", "price": 18, "capacity": 400},
        {"id": 2, "name": "Dear", "price": 24, "capacity": 900},
    ],
}
TEAMS = {7: "Alpha", 8: "Beta"}


def _line(ms: int, game: str, tick: int, team: str, logger: str, msg: str, level: str = "INFO") -> str:
    hh, rest = divmod(ms, 3_600_000)
    mm, rest = divmod(rest, 60_000)
    ss, mmm = divmod(rest, 1000)
    return f"{hh:02d}:{mm:02d}:{ss:02d}.{mmm:03d} [game={game} tick={tick} team={team} request=r] {level:<5} {logger} - {msg}\n"


def _play_and_log(path: Path, ticks: int = 30, seed: int = 3) -> list[dict[str, int | str]]:
    """Play a small game with the engine, writing the lines the real server would log."""
    rng = random.Random(seed)
    world = xray.build_world(SNAPSHOT, PARAMS, ticks, list(TEAMS.values()), 100_000)
    ms = 36_000_000
    out = [
        _line(ms, "none", 0, "admin", "c.h.retail.service.GameService", f"team created: id={i} name={n}")
        for i, n in TEAMS.items()
    ]
    out.append(
        _line(
            ms,
            "none",
            0,
            "admin",
            "c.h.retail.service.GameService",
            f"game created: id=5 name=g map=m ticks={ticks} teams=2",
        )
    )
    out.append(
        _line(
            ms, "5", 0, "admin", "c.h.retail.service.GameService", "game auction started: id=5 name=g teams=2"
        )
    )
    awards = {1: (7, 20_000), 2: (8, 15_000), 3: (7, 30_000)}  # store 4 gets no bid
    for rid, sid in enumerate((1, 2, 3, 4), start=11):
        name = world.stores[sid].name
        ms += 2250
        if sid in awards:
            team_id, price = awards[sid]
            out.append(
                _line(
                    ms - 100,
                    "5",
                    0,
                    TEAMS[team_id],
                    "c.h.retail.service.AuctionService",
                    f"bid placed: round={rid} amount={price} store={name}",
                )
            )
            out.append(
                _line(
                    ms,
                    "5",
                    0,
                    "game-loop",
                    "c.h.retail.service.AuctionService",
                    f"auction round {rid}: awarded to team {team_id} for {price} (HIGH_BIDDER)",
                )
            )
            world.stores[sid].owner = TEAMS[team_id]
            world.balance[TEAMS[team_id]] -= price
            leader = TEAMS[team_id]
        else:
            leader, price = "none", 0
        out.append(
            _line(
                ms,
                "5",
                0,
                "game-loop",
                "c.h.retail.service.SimulationEngine",
                f"auction round {rid} closing: store={name} winner={leader} bid={price}",
            )
        )
    out.append(
        _line(
            ms,
            "5",
            0,
            "game-loop",
            "c.h.retail.service.SimulationEngine",
            "all auction rounds closed; phase=PLAYING reason=auctions_complete",
        )
    )
    server_id = 100  # the server's contract ids do not start at 1 in a campaign
    ids: dict[int, int] = {}
    while not world.finished:
        for sid, store in world.stores.items():
            if store.owner is None:
                continue
            if rng.random() < 0.5 or store.price is None:
                price = rng.choice((30, 38, 43, 47, 200))
                world.set_price(store.owner, sid, price)
                out.append(
                    _line(
                        ms,
                        "5",
                        world.tick,
                        store.owner,
                        "c.h.retail.service.PricingService",
                        f"price set: store={sid} sku=PRODUCE/STANDARD price={price}",
                        "DEBUG",
                    )
                )
            if rng.random() < 0.45:
                sup, qty, dur = rng.choice((1, 2)), rng.randint(20, 160), rng.randint(1, 3)
                offered = world.suppliers[sup].price + rng.choice((0, 0, 1))
                if world.balance[store.owner] >= offered * qty * dur:
                    c = world.submit_contract(store.owner, sup, sid, qty, offered, dur)
                    server_id += 1
                    ids[c.id] = server_id
                    out.append(
                        _line(
                            ms,
                            "5",
                            world.tick,
                            store.owner,
                            "c.h.retail.service.ContractService",
                            f"contract submitted: id={server_id} store={sid} supplier={sup} qty={qty} price={offered} dur={dur}",
                        )
                    )
        for c in list(world.contracts.values()):
            if c.live and rng.random() < 0.08:
                world.cancel_contract(c.team, c.id)
                out.append(
                    _line(
                        ms,
                        "5",
                        world.tick,
                        c.team,
                        "c.h.retail.service.ContractService",
                        f"contract cancelled: id={ids[c.id]} store={c.store_id} supplier={c.supplier_id}",
                    )
                )
        report = world.step()
        ms += 500
        totals = (
            sum(s.delivered for s in report.stores.values()),
            len(report.activated),
            len(report.expired),
            sum(s.sold for s in report.stores.values()),
            sum(s.revenue for s in report.stores.values()),
        )
        out.append(
            _line(
                ms,
                "5",
                world.tick,
                "game-loop",
                "c.h.retail.service.SimulationEngine",
                "tick={} deliveredUnits={} activated={} expired={} sold={} revenue={}".format(
                    world.tick, *totals
                ),
            )
        )
    out.append(
        _line(
            ms,
            "5",
            world.tick,
            "game-loop",
            "c.h.retail.service.GameService",
            f"game finish persisted: id=5 name=g tick={world.tick}",
        )
    )
    out.append(
        _line(
            ms,
            "6",
            0,
            "admin",
            "c.h.retail.service.GameService",
            "game created: id=6 name=next map=m ticks=9 teams=2",
        )
    )
    path.write_text("some banner the parser must skip\n" + "".join(out), encoding="utf-8")
    cheapest = world.cheapest_supplier_price
    standings = []
    for team in TEAMS.values():
        inventory = sum((s.stock or 0) for s in world.stores.values() if s.owner == team) * cheapest
        refunds = sum(world.refund_value(c) for c in world.contracts.values() if c.team == team and c.live)
        standings.append(
            {
                "team": team,
                "score": world.score(team),
                "balance": world.balance[team],
                "revenue": world.revenue[team],
                "inventory": inventory,
                "refunds": refunds,
            }
        )
    return standings


def _replay(path: Path, standings: list[dict[str, int | str]], ticks: int = 30) -> xray.Replay:
    events, names = xray.read_game_log(path, 5)
    return xray.replay_game(
        events,
        names,
        SNAPSHOT,
        PARAMS,
        game_id=5,
        playing_ticks=ticks,
        starting_balance=100_000,
        teams=list(TEAMS.values()),
        standings=standings,
    )


def test_replay_of_a_logged_game_agrees_with_the_game(tmp_path: Path) -> None:
    log = tmp_path / "server.log"
    standings = _play_and_log(log)
    rep = _replay(log, standings)
    assert rep.verified, rep.verdict
    assert rep.ticks == 30 and rep.checked_ticks == 30
    assert {t.owner for t in rep.stores.values()} == {"Alpha", "Beta"}
    assert [r.outcome for r in rep.rounds] == ["HIGH_BIDDER", "HIGH_BIDDER", "HIGH_BIDDER", "NO_BIDS"]
    alpha = xray.team_metrics(rep, "Alpha")
    assert alpha["paid_auction"] == 50_000 and alpha["stores"] == 2
    # The score is the starting cash, less the auction, plus what operating the stores left.
    assert alpha["score"] == 100_000 - alpha["paid_auction"] + alpha["operating_profit"]
    assert alpha["customer_ticks"] > 0 and 0 <= (alpha["fulfilment"] or 0) <= 1


def test_replay_notices_a_result_that_is_not_the_servers(tmp_path: Path) -> None:
    log = tmp_path / "server.log"
    standings = _play_and_log(log)
    standings[0]["balance"] = int(standings[0]["balance"]) + 1
    rep = _replay(log, standings)
    assert not rep.verified and "balance" in rep.verdict


def test_replay_notices_a_missing_price_line(tmp_path: Path) -> None:
    log = tmp_path / "server.log"
    standings = _play_and_log(log)
    lines = log.read_text(encoding="utf-8").splitlines(keepends=True)
    drop = next(i for i, line in enumerate(lines) if "price set:" in line and "price=200" not in line)
    log.write_text("".join(lines[:drop] + lines[drop + 1 :]), encoding="utf-8")
    assert not _replay(log, standings).verified


def test_hindsight_finds_the_best_affordable_pair() -> None:
    zones = {"A": 300, "B": 200, "C": 400}
    stores = {1: ("A",), 2: ("A",), 3: ("B",), 4: ("B", "C"), 5: ("C",)}
    owner = {1: "us", 2: "rival", 3: None, 4: "rival2", 5: None}
    price = {1: 10_000, 2: 30_000, 4: 60_000}
    out = xray.hindsight_portfolio(stores, zones, owner, price, "us", budget=95_000)
    # we own store 1 and share zone A with a rival: 150 customers
    assert out["actual"] == {"stores": [1], "customers": 150.0, "paid": 10_000}
    # the best pair: the two-zone store, which owns B and C outright once its buyer is outbid, and
    # the rival's store in A, which leaves A to us alone (the portfolio is chosen afresh, so the
    # store we really bought is not counted against it)
    assert set(out["best"]["stores"]) == {2, 4} and out["best"]["customers"] == 900.0
    assert out["best"]["cost"] == 30_001 + 60_001
    assert out["capture"] == pytest.approx(150 / 900)
    # with less money the two-zone store is out of reach
    poor = xray.hindsight_portfolio(stores, zones, owner, price, "us", budget=20_000)
    # ... and the best left is what we have (half of A) plus the unsold store in C, shared with
    # the two-zone store: 150 + 200
    assert set(poor["best"]["stores"]) == {1, 5} and poor["best"]["customers"] == 350.0
    assert poor["best"]["cost"] == 10_000 + 1


def test_health_gate_separates_what_invalidates_a_game() -> None:
    kinds = {"us": "spicebot", "them": "opponent"}
    display = {"us": "SpiceBot", "them": "shark"}
    good = {"verified": True, "verdict": "exact", "tick_gap_ms": {"late": 3, "ticks": 1799, "max": 900}}
    health = {"lobby_ready": "2/2", "missing_reports": [], "fatal": [], "focus_late_bids": 0}
    lab.judge(health, kinds, display, {"us": {}, "them": {"uncertain_writes": 2}}, good)
    assert health["ok"] and health["problems"] == []
    assert any("shark" in w for w in health["warnings"]) and any("tick-uri" in w for w in health["warnings"])

    ours = {"lobby_ready": "2/2", "missing_reports": [], "fatal": [], "focus_late_bids": 0}
    lab.judge(ours, kinds, display, {"us": {"deadlines_missed": 1}, "them": {}}, good)
    assert not ours["ok"] and "SpiceBot" in ours["problems"][0]

    for broken in (
        {"lobby_ready": "1/2", "missing_reports": [], "fatal": [], "focus_late_bids": 0},
        {"lobby_ready": "2/2", "missing_reports": ["them"], "fatal": [], "focus_late_bids": 0},
        {"lobby_ready": "2/2", "missing_reports": [], "fatal": [], "focus_late_bids": 1},
    ):
        lab.judge(broken, kinds, display, {"us": {}, "them": {}}, good)
        assert not broken["ok"]

    stalled = {"lobby_ready": "2/2", "missing_reports": [], "fatal": [], "focus_late_bids": 0}
    lab.judge(
        stalled,
        kinds,
        display,
        {"us": {}, "them": {}},
        {"verified": True, "verdict": "exact", "tick_gap_ms": {"late": 90, "ticks": 1799, "max": 2400}},
    )
    assert not stalled["ok"]

    unverified = {"lobby_ready": "2/2", "missing_reports": [], "fatal": [], "focus_late_bids": 0}
    lab.judge(
        unverified,
        kinds,
        display,
        {"us": {}, "them": {}},
        {"verified": False, "verdict": "3 differences", "tick_gap_ms": {}},
    )
    assert not unverified["ok"]
