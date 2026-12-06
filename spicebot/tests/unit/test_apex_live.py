"""The live validation's arithmetic: what is read from a bot's journal and from the server's log.

The matches themselves need the organizers' server (arena/apex_live.py plays them); here the
functions that turn their records into counters are checked on records written by hand.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # the arena package lives beside src/

from arena import apex_live, apex_trace, xray
from arena.duel import FOCUS


def test_formats_name_a_map_and_an_auction() -> None:
    assert apex_live.parse_format("sunday-seq") == {"map": "sunday40", "auctionStrategy": "SEQUENTIAL"}
    assert apex_live.parse_format("generated-par") == {"map": "generated", "auctionStrategy": "ZONE_PARALLEL"}
    assert apex_live.parse_format("default-seq") == {"map": "default", "auctionStrategy": "SEQUENTIAL"}
    with pytest.raises(SystemExit):
        apex_live.parse_format("moon-seq")


def _journal(t0: float, *, src: str, decisions: int, ticks: range, skip: int | None = None) -> list[dict[str, Any]]:
    """One game as a bot records it: a tick record every second, one order answered 100 ms later."""
    recs: list[dict[str, Any]] = [{"t": t0 + 0.5, "kind": "connected", "reason": "open", "_src": src}]
    for k in ticks:
        if k == skip:
            continue
        t = t0 + 10 + k
        recs.append({"t": t, "kind": "tick", "tick": k, "balance": 1000, "_src": src})
        recs.append({"t": t + 0.1, "kind": "action", "action": "order", "tick": k, "outcome": "ok", "_src": src})
        recs.append({"t": t + 0.1, "kind": "write", "route": "POST /contracts", "status": 200, "_src": src})
    end = t0 + 10 + ticks.stop
    recs.append({"t": end, "kind": "game_finished", "rank": 3, "teams": 20, "score": 5, "tick": ticks.stop,
                 "counters": {"decisions": decisions, "decision_ms_max": 4.0, "agent_errors": 0}, "_src": src})
    return recs


def test_a_clean_game_measures_to_zero() -> None:
    journal = _journal(1000.0, src="a", decisions=10, ticks=range(1, 10))
    m = apex_live.game_measures(journal, [], 1000.0, 2000.0, tick_s=1.0, playing_ticks=10)
    assert m["ticks_seen"] == 9 and m["ticks_unseen"] == 0  # the tenth tick arrives with FINISHED
    assert m["actions"] == {"order:ok": 9} and m["writes"] == 9
    assert m["action_lag_ms"]["max"] == pytest.approx(100, abs=1)
    assert m["reconnects"] == 1 and m["result"]["rank"] == 3
    assert apex_live.findings(m) == []


def test_what_went_wrong_is_counted_and_named() -> None:
    journal = _journal(1000.0, src="a", decisions=10, ticks=range(1, 10), skip=4)
    journal += [
        {"t": 1012.3, "kind": "action", "action": "order", "tick": 2, "outcome": "rejected"},
        {"t": 1012.3, "kind": "action", "action": "price", "tick": 2, "outcome": "failed"},
        {"t": 1013.2, "kind": "action", "action": "cancel", "tick": 3, "outcome": "deadline"},
        {"t": 1013.2, "kind": "action", "action": "order", "tick": 3, "outcome": "uncertain"},
        # tick 6 came at 1016.0; this answer came after tick 7 was due
        {"t": 1016.95, "kind": "action", "action": "order", "tick": 6, "outcome": "ok"},
        {"t": 1016.4, "kind": "write", "route": "POST /contracts", "status": 429},
        {"t": 1005.0, "kind": "bid", "accepted": False, "code": "BID_TOO_LOW"},  # lost, not late
        {"t": 1006.0, "kind": "bid", "accepted": False, "code": "ROUND_EXPIRED"},
        {"t": 1007.0, "kind": "bid", "accepted": None},
        {"t": 1008.0, "kind": "bid", "accepted": True},
    ]
    journal.sort(key=lambda r: r["t"])
    logs = [{"t": 1015.0, "event": "strategy_failed_using_fallback"}, {"t": 1015.5, "event": "agent_actions_failed"},
            {"t": 1016.0, "event": "orders_withheld_stale_contracts"}, {"t": 3000.0, "event": "agent_actions_failed"}]
    m = apex_live.game_measures(journal, logs, 1000.0, 2000.0, tick_s=0.9, playing_ticks=10)
    assert (m["rejected"], m["deadlines_missed"], m["uncertain_writes"], m["http_429"]) == (2, 1, 1, 1)
    assert m["ticks_unseen"] == 1 and m["unseen"] == [4]
    assert (m["bids_accepted"], m["bids_refused"], m["late_bids"]) == (1, 2, 2)
    assert m["late_actions"] == 1
    assert (m["fallbacks"], m["exceptions"], m["withheld_stale"]) == (1, 1, 1)  # the record after t1 is another game's
    found = " | ".join(apex_live.findings(m))
    for word in ("rejected", "deadline", "late", "never seen", "fallback", "exception", "uncertain", "429", "withheld"):
        assert word in found
    # ticks a restart test kept the process down for are not held against it
    excused = apex_live.game_measures(journal, logs, 1000.0, 2000.0, tick_s=0.9, playing_ticks=10, excuse=(4, 4))
    assert excused["ticks_unseen"] == 0


def test_counters_of_a_kept_process_are_taken_per_game() -> None:
    """A process that plays game after game counts for its whole life; game 2 gets the difference."""
    journal = _journal(1000.0, src="a", decisions=12, ticks=range(1, 10)) + _journal(2000.0, src="a", decisions=30, ticks=range(1, 10))
    first = apex_live.game_measures(journal, [], 1000.0, 2000.0, tick_s=1.0, playing_ticks=10)
    second = apex_live.game_measures(journal, [], 2000.0, 3000.0, tick_s=1.0, playing_ticks=10)
    assert first["counters"]["decisions"] == 12 and second["counters"]["decisions"] == 18
    assert second["counters"]["decision_ms_max"] == 4.0  # a maximum is not a count
    # a process started for the second game owes nothing to another process's first game
    other = _journal(1000.0, src="a", decisions=12, ticks=range(1, 10)) + _journal(2000.0, src="b", decisions=30, ticks=range(1, 10))
    assert apex_live.game_measures(other, [], 2000.0, 3000.0, tick_s=1.0, playing_ticks=10)["counters"]["decisions"] == 30


def _ev(kind: str, team: str, *data: Any) -> xray.LogEvent:
    return xray.LogEvent(0, team, kind, data)


def test_contracts_live_are_followed_from_the_servers_log() -> None:
    tick = lambda n: _ev("tick", "game-loop", n, 0, 0, 0, 0, 0)  # noqa: E731
    events = [
        _ev("submit", "us", 1, 5, 2, 100, 18, 3),   # signed before tick 1, over after tick 0 + 3
        _ev("submit", "them", 2, 6, 2, 50, 18, 3),
        tick(1),
        _ev("submit", "us", 3, 5, 3, 40, 21, 4),    # signed after tick 1, over after tick 5
        tick(2),
        _ev("cancel", "us", 3, 5, 3),
        _ev("cancel", "them", 2, 6, 2),
        tick(3), tick(4), tick(5),
    ]
    path = apex_live.contract_path(events, "us", 5)
    assert path["live"] == [0, 1, 2, 0, 0, 0] and path["live_qty"] == [0, 100, 140, 0, 0, 0]
    assert path["orders"] == [1, 1, 0, 0, 0, 0] and path["cancels"] == [0, 0, 1, 0, 0, 0]
    assert path["spent"][0] == 100 * 18 * 3 and path["signed"] == 2 and path["peak_live"] == 2


def test_limits_and_a_bad_restart_are_findings() -> None:
    base = {k: 0 for k in ("rejected", "deadlines_missed", "late_bids", "late_actions", "ticks_unseen", "fallbacks",
                           "exceptions", "uncertain_writes", "http_429", "withheld_stale")}
    assert apex_live.findings({**base, "contracts_signed": 700, "contracts_peak_live": 40, "stores": 2}) == []
    near = apex_live.findings({**base, "contracts_signed": 4100, "contracts_peak_live": 230, "stores": 0})
    assert len(near) == 3 and "DNQ" in near[2]
    path = {"score": [1000 * k for k in range(201)], "live_qty": [300] * 100 + [640] * 101, "wasted": [0] * 201}
    r = apex_live.restart_measures(path, kill=100, back=104, ticks=200)
    assert r["supply_ratio_after"] == pytest.approx(2.13, abs=0.01) and r["profit_ratio"] == 1.0
    assert "ordered twice" in " ".join(apex_live.findings({**base, "restart": r}, focus_restart=True))
    sane = apex_live.restart_measures({**path, "live_qty": [300] * 201}, kill=100, back=104, ticks=200)
    assert apex_live.findings({**base, "restart": sane}, focus_restart=True) == []
    # V3C2: one tick of queued re-orders (597 against 444 the ticks around it) is not supply ordered twice.
    blip = [416] * 142 + [597] + [444] * 58
    once = apex_live.restart_measures({**path, "live_qty": blip, "delivered": [400] * 201}, kill=120, back=129, ticks=200)
    assert once["supply_ratio_after"] == pytest.approx(1.07, abs=0.01) and once["delivered_ratio_after"] == 1.0
    assert apex_live.findings({**base, "restart": once}, focus_restart=True) == []


def test_a_traced_game_explains_its_own_score() -> None:
    """The trace reads the engine while the arena's own game function plays: the traced score is
    the game's score, and the parts add up to it."""
    from arena.core import merged_params
    from arena.fastsim import expand_roster

    from spicebot.rules.engine import World

    step = World.step
    seats = expand_roster([{"kind": "spicebot", "strategy": "enhanced_v3", "label": FOCUS},
                           {"kind": "opponent", "name": "kelly_bidder", "count": 3}])
    params = merged_params({"map": "default", "playingTicks": 40, "auctionStrategy": "SEQUENTIAL"})
    out = apex_trace._traced_game({"index": 0, "series": 0, "seed": "postmortem-unit", "map_seed": "postmortem-unit",
                                   "seats": seats, "params": params, "budget": 100_000})
    assert World.step is step  # the engine is left as it was found
    assert "error" not in out, out.get("error")
    t = out["trace"]
    assert t["score"] == out["row"]["score"] and t["stores"] >= 1
    assert t["operating_profit"] == t["score"] - t["cash_after_auction"]
    assert sum(p["profit"] for p in t["phases"].values()) == t["operating_profit"]
    assert t["customers_bought"] > 0 and t["units_sold"] > 0
    assert 15 < t["unit_cost_delivered"] < 40 and 0.0 <= t["fulfilment"] <= 1.0


def test_a_later_game_of_a_series_may_not_be_worse_than_the_first() -> None:
    base = {k: 0 for k in apex_live.SERIES_COUNTS}
    seen = {"first_seen": {"phase": "LOBBY", "after_s": 2.0}}
    first = {**base, **seen, "stores": 2, "action_lag_ms": {"p99": 100.0}}
    same = {**first, "action_lag_ms": {"p99": 119.0}}  # within the noise of a busy machine
    assert apex_live.series_findings([first]) == [] and apex_live.series_findings([first, same, same]) == []
    worse = {**first, "rejected": 2, "action_lag_ms": {"p99": 400.0}, "stores": 0}
    lost = {**first, "first_seen": None}
    found = apex_live.series_findings([first, worse, lost])
    assert len(found) == 2 and found[0].startswith("game 2: rejected 2 (game 1: 0)")
    assert "answer p99 400 ms" in found[0] and "no store" in found[0]
    assert found[1] == "game 3: the game was never discovered by the process"
    # what the first game already had is not held against the later ones
    noisy = {**first, "late_actions": 3}
    assert apex_live.series_findings([noisy, {**noisy, "late_actions": 3}]) == []


def test_a_game_first_seen_after_its_lobby_is_a_finding() -> None:
    journal = _journal(1000.0, src="a", decisions=10, ticks=range(1, 10))
    journal.insert(0, {"t": 1000.2, "kind": "discovered", "phase": "AUCTION", "stores": 40, "_src": "a"})
    m = apex_live.game_measures(journal, [], 1000.0, 2000.0, tick_s=1.0, playing_ticks=10)
    assert m["first_seen"] == {"phase": "AUCTION", "after_s": 0.2}
    assert apex_live.findings(m) == ["the game was first seen in AUCTION (its lobby was missed)"]


def _free_port() -> int:
    import socket

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def test_the_cuttable_link_refuses_drops_and_then_resets() -> None:
    """The outage of game 13 as the relay plays it: connects refused, open connections silent,
    then reset when the link comes back."""
    import socket
    import socketserver
    import threading

    from arena.apex_live import CuttableLink

    class Echo(socketserver.BaseRequestHandler):
        def handle(self) -> None:
            while data := self.request.recv(1024):
                self.request.sendall(data)

    socketserver.ThreadingTCPServer.allow_reuse_address = True
    echo = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Echo)
    threading.Thread(target=echo.serve_forever, daemon=True).start()
    link = CuttableLink(echo.server_address[1], _free_port())
    try:
        old = socket.create_connection(("127.0.0.1", link.port), timeout=2)
        old.sendall(b"ping")
        assert old.recv(16) == b"ping"
        link.cut()
        with pytest.raises(OSError):
            socket.create_connection(("127.0.0.1", link.port), timeout=2)
        old.settimeout(0.5)
        old.sendall(b"lost")
        with pytest.raises(TimeoutError):
            old.recv(16)  # nothing comes back while the link is down
        link.restore()
        old.settimeout(2)
        with pytest.raises(OSError):  # reset: the bot must reconnect
            old.sendall(b"x" * 100_000)
            old.recv(16) or (_ for _ in ()).throw(ConnectionResetError())
        new = socket.create_connection(("127.0.0.1", link.port), timeout=2)
        new.sendall(b"back")
        assert new.recv(16) == b"back"
        new.close()
    finally:
        link.close()
        echo.shutdown()
        echo.server_close()


def test_a_pair_seed_gives_every_arm_the_same_map_and_the_same_rivals(tmp_path: Path) -> None:
    """The final live set compares bots on the same games: the generated map and each seat's random
    choices come from the pair seed, not from the match id and the API keys the server issues."""
    import os

    from arena import apex_live, lab

    class Server:
        url, port = "http://127.0.0.1:1", 1

    seen: list[str | None] = []
    original = lab.LabLiveMatch._spawn
    lab.LabLiveMatch._spawn = lambda self, seat, round_no: seen.append(os.environ.get("ARENA_RNG_SEED"))  # type: ignore[assignment,method-assign]
    try:
        matches = [
            apex_live.SeriesMatch(f"run{k}-sunday-seq-m01", [], {}, 1, Server(), tmp_path, keep=False, lobby_s=0.0,  # type: ignore[arg-type]
                                  same_name=True, restart=None, stalls=[], stall_s=0.0, pair_seed="final/sunday-seq/m01")
            for k in (1, 2)
        ]
        before = os.environ.get("ARENA_RNG_SEED")
        for m in matches:
            m._spawn({"entry": "opus-apex", "team": "opus-apex", "name": f"opus-apex ~{m.id[-4:]}"}, 1)
        assert matches[0].map_seed == matches[1].map_seed == "final/sunday-seq/m01/map"
        assert seen[0] == seen[1] == "final/sunday-seq/m01/opus-apex/opus-apex"
        assert os.environ.get("ARENA_RNG_SEED") == before, "the environment is left as it was"
    finally:
        lab.LabLiveMatch._spawn = original  # type: ignore[method-assign]


def test_the_final_set_pairs_every_arm_on_the_same_games() -> None:
    from arena import apex_final

    runs = apex_final.plan(["apex", "v4", "v3"], "s")
    paired = [r for r in runs if "--pair-seed" in r[2]]
    for cell, _ in apex_final.PAIRED:
        mine = [r for r in paired if r[0].startswith(f"{cell}-")]
        assert sorted(arm for _, arm, _ in mine) == ["apex", "v3", "v4"]
        seeds = {a[a.index("--pair-seed") + 1] for _, _, a in mine}
        assert seeds == {f"s/{cell}"}, "one pair seed per cell, the same for every arm"
    firsts = [next(r for r in paired if r[0].startswith(f"{cell}-"))[1] for cell, _ in apex_final.PAIRED]
    assert len(set(firsts)) == 3, "the arm that plays first changes from cell to cell"
    assert all(arm == "apex" for name, arm, a in runs if "--pair-seed" not in a), "safety runs: the bot under test"
