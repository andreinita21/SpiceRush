"""Live validation: a strategy on the organizers' own server, with the counters that say whether it
is safe to send to the competition.

    export ARENA_JAVA=$HOME/.local/opt/sapmachine-jdk-25.0.5.1/bin/java     (a Java that runs the jar)
    .venv/bin/python -m arena.apex_live --focus '{"kind":"spicebot","strategy":"apex_predator"}' \
        --format sunday-seq --matches 1 --rounds 3 --keep --ticks 500 --tick-ms 500

The focus bot plays in a field of rivals (``arena/duel.py`` ``FIELDS``) on one local server (the
default port, 8080), every bot a separate process with the real runtime (``arena/live.py``). Each
game is rebuilt from the server's log and replayed through our rules engine (``arena/xray.py``).
For every game the focus bot gets one line: place, score, and the counters that must be zero
(rejected actions, missed tick deadlines, decisive bids that arrived late, answers that came after
the next tick, ticks never seen, fallbacks to the baseline, exceptions, uncertain writes, HTTP 429)
plus the contracts signed and the most contracts live at once against the server's limits.

What it can do beyond one clean game:

* ``--rounds N --keep``: a series, N consecutive games on the same server with every bot process
  left running, as in the competition (three rounds) and as the remote launcher runs a bot. The
  games carry the same name and map, so a bot learns of a new game only from the lobby. Anything
  worse in game 2 or 3 than in game 1 is state that survived the game it belonged to.
* ``--restart-at T``: kill the focus process (SIGKILL) at tick T of the first game and start it
  again ``--down-s`` seconds later (E10). The report says how many ticks it missed, whether it
  ordered its supply twice, and how its profit per tick compares before and after.
* ``--stall-at T[,T...]``: freeze the game server (SIGSTOP) for ``--stall-s`` seconds at those ticks:
  requests hang and the events of the following ticks arrive in a burst, as on a loaded server.
* ``--stream-lifetime-s S``: the server closes every event stream S seconds after it opened (it is
  30 minutes on a real server), so every bot reconnects in the middle of the game.
* ``--outage WHEN:S``: the focus bot alone loses the server for S seconds, as both our bots did in
  game 13 (73 s from the start of the auction): its connections go through a relay that then
  refuses new connections and forwards nothing on the open ones, and afterwards resets them.
  ``WHEN`` is ``aN`` (N seconds after the auction of game 1 began) or ``tN`` (tick N of game 1).
* ``--watch NAME``: the same line, and the tick-by-tick path, for a rival in the field.

Formats: ``sunday-seq`` (the practice map, SEQUENTIAL), ``generated-par`` (a generated map,
ZONE_PARALLEL), ``default-seq`` (the organizers' Default map); any ``<map>-<seq|par>`` works.

One game server and its bots at a time. The server is started here and stopped here, by PID; a
server already answering on the port is never used and never stopped.
"""

from __future__ import annotations

import argparse
import asyncio
import calendar
import contextlib
import json
import os
import re
import signal
import statistics
import subprocess
import sys
import threading
import time
import traceback
from collections import Counter
from pathlib import Path
from typing import Any

import httpx

from arena import lab, xray
from arena.core import VAR, base_settings, dumps, merged_params, server_game_fields, validate_spec
from arena.duel import FIELDS, FOCUS
from arena.live import DEFAULT_PORT
from spicebot.tools.local_organizer import ADMIN_SECRET, Organizer

MAPS = ("sunday40", "generated", "default")
AUCTIONS = {"seq": "SEQUENTIAL", "par": "ZONE_PARALLEL"}
#: The server's limits per team (application.yml): contracts in a game, and queued or active at once.
TOTAL_CONTRACT_LIMIT = 5_000
LIVE_CONTRACT_LIMIT = 256
#: Refusal codes of a bid that reached the server after its round had closed.
LATE_BID_CODES = ("ROUND_EXPIRED", "NO_OPEN_ROUND", "ROUND_CLOSED", "DEADLINE")
#: Log events that mean the strategy failed and something else decided (or nothing did).
FAILURE_EVENTS = ("strategy_failed_using_fallback", "agent_actions_failed", "agent_auction_bid_failed", "early_bid_failed",
                  "round_task_failed")


def parse_format(name: str) -> dict[str, Any]:
    game_map, _, auction = name.rpartition("-")
    game_map = {"sunday": "sunday40"}.get(game_map, game_map)
    if game_map not in MAPS or auction not in AUCTIONS:
        raise SystemExit(f"unknown format {name!r}: expected <{'|'.join(MAPS)}>-<seq|par>")
    return {"map": game_map, "auctionStrategy": AUCTIONS[auction]}


def parse_outage(text: str) -> dict[str, Any]:
    when, _, seconds = text.partition(":")
    if not re.fullmatch(r"[at]\d+(\.\d+)?", when) or not seconds:
        raise SystemExit(f"--outage {text!r}: expected aN:S (N s into the auction) or tN:S (tick N), S seconds")
    return {"when": when, "seconds": float(seconds)}


def _safe(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "_", name)


# --------------------------------------------------------------------------- the match


class CuttableLink:
    """A TCP relay on ``port`` to the game server on ``target``, for one bot. ``cut()``: new
    connections are refused (the bot sees ``ConnectError``) and nothing more is forwarded on the
    open ones (its stream falls silent, its requests time out), as when a network drops packets.
    ``restore()``: the open connections are reset and new ones accepted again."""

    #: Bytes read at a time on each side of a relayed connection.
    CHUNK = 65_536

    def __init__(self, target: int, port: int) -> None:
        self.target, self.port = target, port
        self.url = f"http://127.0.0.1:{port}"
        self._cut = False
        self._server: asyncio.base_events.Server | None = None
        self._conns: set[asyncio.StreamWriter] = set()
        self._loop = asyncio.new_event_loop()
        threading.Thread(target=self._loop.run_forever, name="cuttable-link", daemon=True).start()
        self._call(self._listen())

    def _call(self, coro: Any) -> Any:
        return asyncio.run_coroutine_threadsafe(coro, self._loop).result(timeout=10)

    async def _listen(self) -> None:
        self._server = await asyncio.start_server(self._relay, "127.0.0.1", self.port)

    async def _relay(self, down_r: asyncio.StreamReader, down_w: asyncio.StreamWriter) -> None:
        try:
            up_r, up_w = await asyncio.open_connection("127.0.0.1", self.target)
        except OSError:
            down_w.transport.abort()
            return
        self._conns.update((down_w, up_w))
        await asyncio.gather(self._pipe(down_r, up_w), self._pipe(up_r, down_w), return_exceptions=True)
        self._conns.difference_update((down_w, up_w))

    async def _pipe(self, r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
        try:
            while data := await r.read(self.CHUNK):
                if not self._cut:  # cut: dropped, as by a dead link
                    w.write(data)
                    await w.drain()
        finally:
            w.transport.abort()

    async def _do_cut(self) -> None:
        self._cut = True
        if self._server is not None:
            self._server.close()  # stops listening: a connect is refused
            self._server = None

    async def _do_restore(self) -> None:
        for w in list(self._conns):
            w.transport.abort()
        self._conns.clear()
        self._cut = False
        await self._listen()

    def cut(self) -> None:
        self._call(self._do_cut())

    def restore(self) -> None:
        self._call(self._do_restore())

    def close(self) -> None:
        with contextlib.suppress(Exception):
            self._call(self._do_cut())
        self._loop.call_soon_threadsafe(self._loop.stop)


class SeriesMatch(lab.LabLiveMatch):
    """The arena's live match with what a validation needs: bot processes that can stay up from one
    game to the next, a focus process that can be killed and started again, and a server that can
    be frozen for a moment."""

    #: One match at a time here, so the bots need not stand back for other matches' servers; at a
    #: lower priority they would lose the processor to whatever else the machine is doing.
    niceness = 0

    def __init__(self, match_id: str, roster: list[dict[str, Any]], params: dict[str, Any], rounds: int,
                 server: lab.LabServer, out_dir: Path, *, keep: bool, lobby_s: float, same_name: bool,
                 restart: dict[str, Any] | None, stalls: list[int], stall_s: float,
                 outage: dict[str, Any] | None = None, pair_seed: str | None = None) -> None:
        super().__init__(match_id, roster, params, rounds, server)
        self.outage = outage
        #: With a pair seed the map and every seat's random choices come from it, not from the match id
        #: and the API keys: two matches with the same pair seed differ only in the focus bot.
        self.pair_seed = pair_seed
        self.map_seed = f"{pair_seed}/map" if pair_seed else None
        self.link = CuttableLink(server.port, server.port + 1) if outage else None
        self.dir = out_dir / "bots" / match_id
        self.keep = keep
        self.lobby_s = lobby_s
        self.same_name = same_name
        self.restart = restart
        self.stalls = sorted(stalls)
        self.stall_s = stall_s
        self.incidents: list[dict[str, Any]] = []
        self.bot_dirs: dict[str, list[str]] = {}
        self.windows: list[dict[str, Any]] = []
        self._live: dict[str, subprocess.Popen[Any]] = {}

    # ------------------------------------------------------------------ processes

    def _spawn(self, seat: dict[str, Any], round_no: int) -> subprocess.Popen[Any]:
        saved = os.environ.get("ARENA_RNG_SEED")
        if self.pair_seed:
            # the seat's label in the line-up, the same whichever bot sits in the focus seat
            os.environ["ARENA_RNG_SEED"] = f"{self.pair_seed}/{seat.get('entry')}/{seat.get('team')}"
        direct = self.server.url
        if self.link is not None and seat.get("entry") == FOCUS:
            self.server.url = self.link.url  # only this bot's base URL goes through the relay
        try:
            return super()._spawn(seat, round_no)
        finally:
            self.server.url = direct
            if saved is None:
                os.environ.pop("ARENA_RNG_SEED", None)
            else:
                os.environ["ARENA_RNG_SEED"] = saved

    def _start(self, seat: dict[str, Any], round_no: int, suffix: str = "") -> subprocess.Popen[Any]:
        name = seat["name"] + suffix
        proc = self._spawn({**seat, "name": name}, round_no)
        self.bot_dirs.setdefault(seat["name"], []).append(str(self.dir / f"round{round_no}" / _safe(name)))
        self._live[seat["name"]] = proc
        return proc

    def _stop_procs(self) -> None:
        procs = [p for _, p in self._procs if p.poll() is None]
        for p in procs:
            with contextlib.suppress(OSError):
                p.send_signal(signal.SIGINT)  # the runner stops after the current step and writes its summary
        deadline = time.time() + 10
        while time.time() < deadline and any(p.poll() is None for p in procs):
            time.sleep(0.2)
        super()._stop_procs()
        self._live = {}

    def _focus_seat(self) -> dict[str, Any]:
        return next(s for s in self.seats if s["entry"] == FOCUS)

    def _inject_outage(self, round_no: int) -> None:
        o = self.outage
        if o is None or self.link is None or round_no != 1:
            return
        now = time.time()
        if "cut" not in o:
            if o["when"].startswith("a"):
                if self.phase == "AUCTION":
                    o.setdefault("auction_seen", now)
                    due = now - o["auction_seen"] >= float(o["when"][1:])
                else:
                    due = False
            else:
                due = self.phase == "PLAYING" and self.tick >= int(o["when"][1:])
            if due:
                self.link.cut()
                o["cut"], o["cut_phase"], o["cut_tick"] = now, self.phase, self.tick
                self.say(f"outage test: focus bot cut off ({self.phase}, tick {self.tick})")
        elif "restored" not in o and now - o["cut"] >= o["seconds"]:
            self.link.restore()
            o["restored"], o["restored_phase"], o["restored_tick"] = now, self.phase, self.tick
            self.incidents.append({"round": round_no, "what": "focus bot cut off", "from": o["cut"], "to": now,
                                   "phase": o["cut_phase"], "tick": o["cut_tick"]})
            self.say(f"outage test: focus bot reconnected ({self.phase}, tick {self.tick})")

    def _inject(self, round_no: int) -> None:
        """Faults asked for on the command line, at their tick of the first game."""
        self._inject_outage(round_no)
        if round_no != 1 or self.phase != "PLAYING":
            return
        r = self.restart
        if r is not None:
            seat = self._focus_seat()
            if "killed" not in r and self.tick >= r["tick"]:
                proc = self._live.get(seat["name"])
                if proc is not None and proc.poll() is None:
                    proc.kill()
                r["killed"], r["killed_tick"] = time.time(), self.tick
                self.say(f"restart test: focus process killed at tick {self.tick}")
            elif "killed" in r and "respawned" not in r and time.time() - r["killed"] >= r["down_s"]:
                proc = self._start(seat, round_no, suffix="__restarted")
                self._procs = [(s, proc if s["name"] == seat["name"] else p) for s, p in self._procs]
                r["respawned"], r["respawned_tick"] = time.time(), self.tick
                self.say(f"restart test: focus process started again at tick {self.tick}")
        if self.stalls and self.tick >= self.stalls[0] and self.server.proc is not None:
            at = self.stalls.pop(0)
            pid = self.server.proc.pid
            os.kill(pid, signal.SIGSTOP)
            try:
                time.sleep(self.stall_s)
            finally:
                os.kill(pid, signal.SIGCONT)
            self.incidents.append({"round": round_no, "what": "server frozen", "tick": self.tick, "asked_at": at,
                                   "seconds": self.stall_s, "t": time.time()})
            self.say(f"stall test: server frozen for {self.stall_s:g} s at tick {self.tick}")

    # ------------------------------------------------------------------ one game

    def _play_round(self, org: Organizer, round_no: int, label: str, map_id: int | None) -> None:
        """As ``LiveMatch._play_round``, except that processes may outlive the game (``keep``), dead
        ones are noted, and faults are injected while the game runs."""
        p = self.params
        self.status = "lobby"
        window: dict[str, Any] = {"round": round_no, "t0": time.time()}
        extra = {"name": f"apex-{self.id[-6:]}"} if self.same_name else {}
        game_id = org.new_game(
            [s["id"] for s in self.seats], map_id=map_id,
            playing_ticks=int(p["playingTicks"]), tick_interval_ms=int(p["tickIntervalMs"]),
            auction_round_s=int(p["auctionRoundDurationSeconds"]), starting_balance=int(p["startingBalance"]),
            competitionLabel=label, **server_game_fields(p), **extra,
        )
        self.game_id = window["game_id"] = game_id
        self.windows.append(window)
        procs = []
        started = 0
        for s in self.seats:
            proc = self._live.get(s["name"])
            if proc is None or proc.poll() is not None:
                if proc is not None:
                    self.incidents.append({"round": round_no, "team": s["name"], "entry": s["entry"],
                                           "what": "process had ended before this game", "exit": proc.returncode})
                proc = self._start(s, round_no)
                started += 1
            procs.append((s, proc))
        self._procs = procs
        self.say(f"game {round_no}/{self.rounds}: {game_id} published; {started} bots started, "
                 f"{len(procs) - started} kept from the game before")

        deadline = time.time() + 45
        while time.time() < deadline and not self._stop:
            self._poll()
            if all(self.connected.get(s["name"]) for s in self.seats):
                break
            time.sleep(0.5)
        ready = sum(1 for s in self.seats if self.connected.get(s["name"]))
        window["lobby_ready"] = f"{ready}/{len(self.seats)}"
        self.say(f"connected in the lobby: {ready}/{len(self.seats)}")
        time.sleep(self.lobby_s if round_no > 1 and self.keep else 1.0)
        org.start_auction(game_id)
        self.status = "auction"

        tick_s = int(p["tickIntervalMs"]) / 1000
        stores = int((self.map or {}).get("stores", 24))
        nominal_s = stores * (int(p["auctionRoundDurationSeconds"]) + 1.5) + int(p["playingTicks"]) * tick_s
        stall_s = max(120.0, 40 * tick_s, 6 * (int(p["auctionRoundDurationSeconds"]) + 1.5))
        hard_cap_s = 6 * nominal_s + 600
        began = time.time()
        last_phase, progress, progress_at = None, None, time.time()
        gave_up = None
        died: set[str] = set()
        while not self._stop:
            self._poll()
            now = time.time()
            if self.phase != last_phase:
                last_phase = self.phase
                if self.phase == "PLAYING":
                    self.status = "playing"
                    window["playing_t"] = now
            if self.phase == "FINISHED" and self.tick > 0:
                break
            self._inject(round_no)
            for s, proc in self._procs:
                r = self.restart
                killed = r is not None and "killed" in r and "respawned" not in r and s["entry"] == FOCUS
                if proc.poll() is not None and s["name"] not in died and not killed:
                    died.add(s["name"])
                    self.incidents.append({"round": round_no, "team": s["name"], "entry": s["entry"],
                                           "what": "process ended during the game", "exit": proc.returncode,
                                           "phase": self.phase, "tick": self.tick})
            mark = (self.phase, self.tick, sum(len(v) for v in self.owned.values()))
            if mark != progress:
                progress, progress_at = mark, now
            elif now - progress_at > stall_s:
                gave_up = f"the game stopped moving for {stall_s:.0f} s (phase {self.phase}, tick {self.tick})"
                break
            if now - began > hard_cap_s:
                gave_up = f"the game ran over {hard_cap_s / 60:.0f} min (phase {self.phase}, tick {self.tick})"
                break
            time.sleep(min(1.0, max(0.25, tick_s / 2)))
        if self._stop or gave_up:
            with contextlib.suppress(RuntimeError):
                org.cancel(game_id)  # never leave a running game behind
            self._stop_procs()
            if self._stop:
                self.status = "stopped"
                return
            raise RuntimeError(f"game {round_no}: {gave_up}; cancelled")

        results = None
        for _ in range(30):
            with contextlib.suppress(RuntimeError):
                results = org.results(game_id)
                if results.get("resultsAvailable"):
                    break
            time.sleep(1.0)
        if self.keep and round_no < self.rounds:
            time.sleep(3.0)  # every bot records the end of the game; the processes stay
        else:
            wait_until = time.time() + (5 if self.keep else 15)
            while time.time() < wait_until and any(proc.poll() is None for _, proc in self._procs):
                time.sleep(0.5)
            self._stop_procs()
        window["t1"] = time.time()
        by_name = {s["name"]: s for s in self.seats}
        lobby_class = {}
        with contextlib.suppress(httpx.HTTPError):
            for t in self._get("/admin/lobby").get("teams", []):
                lobby_class[t["name"]] = t.get("classificationStatus")
        standings = []
        for row in (results or {}).get("standings", []):
            seat = by_name.get(row["teamName"])
            if seat is None:
                continue
            standings.append({
                "rank": row["rank"], "team": seat["name"], "display": seat["team"], "entry": seat["entry"],
                "score": row["finalScore"], "balance": row["balance"], "revenue": row["totalRevenue"],
                "inventory": row["inventoryValue"], "refunds": row["contractRefundValue"],
                "stores": row["ownedStores"], "classification": lobby_class.get(seat["name"]),
            })
        self.round_results.append({"round": round_no, "game_id": game_id, "standings": standings})
        self.say(f"game {round_no} finished; first: {standings[0]['display'] if standings else '?'}")


# --------------------------------------------------------------------------- what the bots wrote


def _epoch(ts: str) -> float:
    """``2026-12-06T01:02:03.456Z`` (the bot's log) as seconds since the epoch."""
    return calendar.timegm(time.strptime(ts[:19], "%Y-%m-%dT%H:%M:%S")) + int(ts[20:23] or 0) / 1000


def read_bot(dirs: list[str]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any] | None]:
    """Journal records, log records at WARNING and above (both with ``t`` in epoch seconds, in time
    order) and the last summary a process of this seat wrote on its way out."""
    journal: list[dict[str, Any]] = []
    logs: list[dict[str, Any]] = []
    summary = None
    for d in dirs:
        base = Path(d)
        for path in sorted(base.glob("journal/*.jsonl")):
            with path.open(encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    with contextlib.suppress(ValueError):
                        rec = json.loads(line)
                        rec["_src"] = str(path)
                        journal.append(rec)
        for path in sorted(base.glob("logs/*.log")):
            with path.open(encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    if '"level":"INFO"' in line or '"level":"DEBUG"' in line:
                        continue
                    with contextlib.suppress(ValueError, KeyError):
                        rec = json.loads(line)
                        rec["t"] = _epoch(rec["ts"])
                        logs.append(rec)
        with contextlib.suppress(OSError, ValueError):
            summary = json.loads((base / "summary.json").read_text(encoding="utf-8"))
    journal.sort(key=lambda r: r.get("t", 0.0))
    logs.sort(key=lambda r: r["t"])
    return journal, logs, summary


def _pct(values: list[float], q: float) -> float | None:
    if not values:
        return None
    s = sorted(values)
    return s[min(len(s) - 1, int(q * len(s)))]


def game_measures(journal: list[dict[str, Any]], logs: list[dict[str, Any]], t0: float, t1: float, *,
                  tick_s: float, playing_ticks: int, excuse: tuple[int, int] | None = None) -> dict[str, Any]:
    """One seat in one game, from what its own process recorded between ``t0`` and ``t1``.

    ``excuse`` is a range of ticks the process was down for on purpose (the restart test)."""
    recs = [r for r in journal if t0 <= r.get("t", 0.0) < t1]
    ticks = [(r["t"], int(r["tick"])) for r in recs if r.get("kind") == "tick"]
    seen = {k for _, k in ticks}
    # The last tick arrives with the phase FINISHED and is not a decision point.
    unseen = [k for k in range(1, playing_ticks) if k not in seen and not (excuse and excuse[0] <= k <= excuse[1])]
    actions = Counter(f"{r.get('action')}:{r.get('outcome')}" for r in recs if r.get("kind") == "action")
    rejected = sum(n for k, n in actions.items() if k.endswith((":rejected", ":failed")))
    deadline = sum(n for k, n in actions.items() if k.endswith(":deadline"))
    uncertain = sum(n for k, n in actions.items() if k.endswith(":uncertain"))
    unaffordable = actions.get("order:skipped_unaffordable", 0)
    writes = [r for r in recs if r.get("kind") == "write"]
    status = Counter(int(r.get("status") or 0) for r in writes)
    bids = [r for r in recs if r.get("kind") == "bid"]
    late_bids = sum(1 for r in bids if (r.get("accepted") is False and r.get("code") in LATE_BID_CODES)
                    or r.get("accepted") is None)
    # How long after the tick event each action was answered; one that comes after the next tick is
    # due found a different game state than the one it was decided on.
    lags: list[float] = []
    late_actions = 0
    i = 0
    for r in recs:
        if r.get("kind") != "action" or not ticks:
            continue
        while i + 1 < len(ticks) and ticks[i + 1][0] <= r["t"]:
            i += 1
        if ticks[i][0] <= r["t"]:
            lag = r["t"] - ticks[i][0]
            lags.append(lag * 1000)
            late_actions += lag > tick_s
    events = Counter(r.get("event") for r in logs if t0 <= r["t"] < t1)
    finished = [r for r in recs if r.get("kind") == "game_finished"]
    # How the process came to know the game: a kept process reads the world again when it notices
    # the new game, a new process when it starts.
    found = next((r for r in recs if r.get("kind") == "discovered"), None)
    counters = None
    if finished:
        last = finished[-1]
        counters = dict(last.get("counters") or {})
        # Counters run for the life of the process: take off what the same process had counted at
        # the end of its previous game.
        before = [r for r in journal if r.get("kind") == "game_finished" and r.get("t", 0.0) < t0
                  and r.get("_src") == last.get("_src")]
        if before:
            prev = before[-1].get("counters") or {}
            for k, v in list(counters.items()):
                if k != "decision_ms_max" and isinstance(v, int | float) and isinstance(prev.get(k), int | float):
                    counters[k] = v - prev[k]
    return {
        "ticks_seen": len(seen), "ticks_unseen": len(unseen), "unseen": unseen[:20],
        "actions": dict(sorted(actions.items())),
        "rejected": rejected, "deadlines_missed": deadline, "uncertain_writes": uncertain,
        "skipped_unaffordable": unaffordable,
        "writes": len(writes), "http_429": status.get(429, 0),
        "http_other_errors": {str(k): n for k, n in sorted(status.items()) if k >= 400 and k != 429},
        "bids_accepted": sum(1 for r in bids if r.get("accepted")),
        "bids_refused": sum(1 for r in bids if r.get("accepted") is False), "late_bids": late_bids,
        "action_lag_ms": {"median": _pct(lags, 0.5), "p99": _pct(lags, 0.99), "max": max(lags) if lags else None},
        "late_actions": late_actions,
        "fallbacks": events.get("strategy_failed_using_fallback", 0),
        "exceptions": sum(events.get(e, 0) for e in FAILURE_EVENTS[1:]),
        "reconnects": sum(1 for r in recs if r.get("kind") == "connected"),
        "withheld_stale": events.get("orders_withheld_stale_contracts", 0),
        "first_seen": {"phase": found.get("phase"), "after_s": round(found["t"] - t0, 2)} if found else None,
        "log_events": {str(k): n for k, n in sorted(events.items(), key=lambda kv: str(kv[0]))},
        "counters": counters,
        "result": {k: finished[-1].get(k) for k in ("rank", "teams", "score", "tick")} if finished else None,
    }


def contract_path(events: list[xray.LogEvent], team: str, ticks: int) -> dict[str, Any]:
    """Contracts of one team through the game, from the server's log: signed and cancelled between
    one tick and the next, and how many (and how many units per tick) were queued or active after
    each tick. A contract signed after tick T with duration D is over after tick T + D."""
    live: dict[int, tuple[int, int]] = {}
    orders, cancels, live_n, live_qty, spent = [0] * (ticks + 1), [0] * (ticks + 1), [0] * (ticks + 1), [0] * (ticks + 1), [0] * (ticks + 1)
    tick = 0
    total = 0
    for ev in events:
        if ev.kind == "tick":
            tick = min(ticks, int(ev.data[0]))
            for cid in [c for c, (end, _) in live.items() if end <= tick]:
                del live[cid]
            live_n[tick], live_qty[tick] = len(live), sum(q for _, q in live.values())
        elif ev.team != team:
            continue
        elif ev.kind == "submit":
            cid, _sid, _sup, qty, price, dur = ev.data
            live[cid] = (tick + dur, qty)
            orders[tick] += 1
            spent[tick] += qty * price * dur
            total += 1
        elif ev.kind == "cancel" and ev.data[0] in live:
            del live[ev.data[0]]
            cancels[tick] += 1
    return {"orders": orders, "cancels": cancels, "live": live_n, "live_qty": live_qty, "spent": spent,
            "signed": total, "peak_live": max(live_n) if live_n else 0}


def team_path(rep: xray.Replay, events: list[xray.LogEvent], team: str) -> dict[str, Any]:
    """Tick by tick: score, cash, contracts, and the shelves of the team's stores (index = tick)."""
    led = rep.ledgers[team]
    con = contract_path(events, team, rep.ticks)
    stores = [t for t in rep.stores.values() if t.owner == team]

    def total(field: str) -> list[int]:
        return [0, *(sum(getattr(t, field)[i] for t in stores) for i in range(rep.ticks))]

    return {
        "score": [rep.starting_balance - led.paid_auction, *led.score], "balance": [rep.starting_balance - led.paid_auction, *led.balance],
        **con, "stock": total("stock"), "sold": total("sold"), "willing": total("willing"),
        "delivered": total("delivered"), "wasted": total("wasted"),
        "price": [[0, *t.price] for t in stores], "rating": [[0.0, *(round(x, 3) for x in t.rating)] for t in stores],
    }


def _ratio(path: dict[str, Any], key: str, a: int, b: int, c: int, d: int, ticks: int) -> float | None:
    """Mean of ``path[key]`` over ticks a..b against its mean over c..d (None without data)."""
    def mean(lo: int, hi: int) -> float | None:
        vals = path.get(key, [])[max(0, lo):min(ticks, hi) + 1]
        return sum(vals) / len(vals) if vals else None
    after, before = mean(a, b), mean(c, d)
    return round(after / before, 2) if after is not None and before else None


def restart_measures(path: dict[str, Any], kill: int, back: int, ticks: int) -> dict[str, Any]:
    """Was the bot sane after the restart: supply not ordered twice, profit per tick as before."""
    def slope(a: int, b: int) -> float | None:
        a, b = max(0, a), min(ticks, b)
        return (path["score"][b] - path["score"][a]) / (b - a) if b > a else None

    before_qty = path["live_qty"][max(0, kill - 1)]
    after = [path["live_qty"][k] for k in range(min(ticks, back + 3), min(ticks, back + 30) + 1)]
    # The median, not the maximum: contracts just ordered count while they wait in the queue, so
    # one tick of re-ordering made a peak of 1.44x in V3C2 with deliveries equal to sales.
    typical = statistics.median(after) if after else None
    pre, post = slope(kill - 40, kill), slope(back + 10, back + 50)
    return {
        "killed_tick": kill, "back_tick": back,
        "contracted_units_before": before_qty, "contracted_units_after_max": max(after) if after else None,
        "supply_ratio_after": round(typical / before_qty, 2) if typical is not None and before_qty else None,
        "delivered_ratio_after": _ratio(path, "delivered", back + 3, back + 30, kill - 28, kill, ticks),
        "wasted_before_40": sum(path["wasted"][max(0, kill - 40):kill]),
        "wasted_after_40": sum(path["wasted"][back:min(ticks, back + 40)]),
        "profit_per_tick_before": round(pre) if pre is not None else None,
        "profit_per_tick_after": round(post) if post is not None else None,
        "profit_ratio": round(post / pre, 2) if pre and post is not None else None,
    }


# --------------------------------------------------------------------------- one match, start to record


def play(job: dict[str, Any], server: lab.LabServer, out_dir: Path) -> dict[str, Any]:
    match = SeriesMatch(job["match_id"], job["roster"], job["params"], job["rounds"], server, out_dir,
                        keep=job["keep"], lobby_s=job["lobby_s"], same_name=job["same_name"],
                        restart=job.get("restart"), stalls=list(job.get("stalls") or []), stall_s=job.get("stall_s", 0.0),
                        outage=job.get("outage"), pair_seed=job.get("pair_seed"))
    snapshots: dict[int, dict[str, Any]] = {}
    stop = threading.Event()

    def observe() -> None:
        with httpx.Client(base_url=server.url, headers={"X-Admin-Secret": ADMIN_SECRET}, timeout=8.0) as http:
            while not stop.is_set():
                gid = match.game_id
                if gid and gid not in snapshots and match.status in ("auction", "playing"):
                    with contextlib.suppress(Exception):  # retried on the next pass
                        snapshots[gid] = lab.capture_world(http)
                stop.wait(0.3)

    watcher = threading.Thread(target=observe, daemon=True)
    watcher.start()
    started = time.time()
    try:
        match.run()
    finally:
        stop.set()
        watcher.join(timeout=10)
        if match.link is not None:
            match.link.close()

    p = match.params
    tick_s = int(p["tickIntervalMs"]) / 1000
    playing_ticks = int(p["playingTicks"])
    seats = [s for s in match.seats if "name" in s]
    seat_rows = [{"name": s["name"], "team": s["team"], "entry": s["entry"], "kind": s["spec"].get("kind")} for s in seats]
    watched = [s for s in seats if s["entry"] == FOCUS or s["entry"] in job["watch"] or s["spec"].get("name") in job["watch"]]
    bots = {s["name"]: read_bot(match.bot_dirs.get(s["name"], [])) for s in seats}
    record: dict[str, Any] = {
        "match_id": job["match_id"], "format": job["format"], "field": job["field"], "status": match.status,
        "error": match.error, "elapsed_s": round(time.time() - started, 1), "params": p, "map": match.map,
        "keep": job["keep"], "incidents": match.incidents, "restart": match.restart, "outage": match.outage, "games": [],
        "seats": seat_rows, "log": match.log[-60:],
    }
    for idx, rr in enumerate(match.round_results):
        window = match.windows[idx]
        t0 = window["t0"]
        t1 = match.windows[idx + 1]["t0"] if idx + 1 < len(match.windows) else time.time() + 1
        game: dict[str, Any] = {"round": rr["round"], "game_id": rr["game_id"], "lobby_ready": window.get("lobby_ready"),
                                "standings": rr["standings"], "seats": {}, "problems": []}
        rep = events = None
        snap = snapshots.get(rr["game_id"])
        if snap is None or not rr["standings"]:
            game["problems"].append("no map snapshot or no final standings: the game cannot be replayed")
        else:
            try:
                x, rep = lab.build_xray(server.log_path, rr["game_id"], snap, p, seat_rows, rr["standings"])
                events, _ = xray.read_game_log(server.log_path, rr["game_id"])
                game["xray"] = {k: x[k] for k in ("verified", "verdict", "tick_gap_ms", "ticks", "cheapest")}
                game["teams"] = [{k: m.get(k) for k in (
                    "team", "entry", "rank", "score", "stores", "paid_auction", "contracts", "cancels", "queued_expired",
                    "unit_cost_delivered", "price_mean", "customers_first", "customers_last", "fulfilment",
                    "waste_share", "rating_last_mean", "profit_per_customer_tick")} for m in x["teams"]]
                gaps = x["tick_gap_ms"]
                if not x["verified"]:
                    game["problems"].append(f"the replay does not agree with the server: {x['verdict']}")
                if gaps.get("ticks") and (gaps.get("late") or 0) / gaps["ticks"] > lab.LATE_SHARE_LIMIT:
                    game["problems"].append(f"{gaps['late']} of {gaps['ticks']} server ticks came late "
                                            f"(longest {gaps.get('max')} ms): the machine was overloaded")
            except Exception as exc:
                game["problems"].append(f"X-ray failed: {type(exc).__name__}: {exc}")
                game["xray_error"] = traceback.format_exc(limit=6)
        rank_of = {row["team"]: row for row in rr["standings"]}
        for s in seats:
            journal, logs, summary = bots[s["name"]]
            focus = s["entry"] == FOCUS
            excuse = None
            r = match.restart
            if focus and rr["round"] == 1 and r and "killed_tick" in r:
                back = [k for t, k in ((x["t"], int(x["tick"])) for x in journal if x.get("kind") == "tick")
                        if t >= r.get("respawned", r["killed"])]
                r["back_tick"] = min(back) if back else None
                excuse = (r["killed_tick"], (min(back) if back else playing_ticks))
            m = game_measures(journal, logs, t0, t1, tick_s=tick_s, playing_ticks=playing_ticks, excuse=excuse)
            row = rank_of.get(s["name"]) or {}
            m.update(entry=s["entry"], display=s["team"], rank=row.get("rank"), score=row.get("score"),
                     stores=row.get("stores"), classification=row.get("classification"))
            if rep is not None and events is not None:
                con = contract_path(events, s["name"], rep.ticks)
                m["contracts_signed"], m["contracts_peak_live"] = con["signed"], con["peak_live"]
                if s in watched:
                    m["path"] = team_path(rep, events, s["name"])
                    if excuse and m["path"] and r and r.get("back_tick"):
                        m["restart"] = restart_measures(m["path"], r["killed_tick"], r["back_tick"], rep.ticks)
            if summary is not None and not job["keep"]:
                m["summary_counters"] = summary.get("counters")
                m["api_counts"] = (summary.get("api") or {}).get("counts")
            m["findings"] = findings(m, focus_restart=bool(excuse))
            game["seats"][s["name"]] = m
        record["games"].append(game)
    lab._write_json(out_dir / "matches" / f"{job['match_id']}.json", record)
    return record


def findings(m: dict[str, Any], *, focus_restart: bool = False) -> list[str]:
    """What must be zero and is not."""
    out = []
    for key, label in (
        ("rejected", "rejected actions"), ("deadlines_missed", "actions that missed the tick deadline"),
        ("late_bids", "decisive bids that arrived late"), ("late_actions", "answers after the next tick"),
        ("ticks_unseen", "ticks never seen"), ("fallbacks", "fallbacks to the baseline"),
        ("exceptions", "exceptions in the strategy"), ("uncertain_writes", "uncertain writes"),
        ("http_429", "HTTP 429"), ("withheld_stale", "ticks with orders withheld (stale contracts)"),
    ):
        if m.get(key):
            out.append(f"{m[key]} {label}")
    if (m.get("contracts_signed") or 0) > 0.8 * TOTAL_CONTRACT_LIMIT:
        out.append(f"{m['contracts_signed']} contracts signed (limit {TOTAL_CONTRACT_LIMIT})")
    if (m.get("contracts_peak_live") or 0) > 0.8 * LIVE_CONTRACT_LIMIT:
        out.append(f"{m['contracts_peak_live']} contracts live at once (limit {LIVE_CONTRACT_LIMIT})")
    if m.get("stores") == 0:
        out.append("no store (DNQ)")
    seen = m.get("first_seen")
    if seen and seen.get("phase") not in (None, "LOBBY"):
        out.append(f"the game was first seen in {seen['phase']} (its lobby was missed)")
    r = m.get("restart")
    if focus_restart and r:
        if r.get("supply_ratio_after") and r["supply_ratio_after"] > 1.3:
            out.append(f"supply {r['supply_ratio_after']}x after the restart (ordered twice)")
        if r.get("profit_ratio") is not None and r["profit_ratio"] < 0.8:
            out.append(f"profit per tick {r['profit_ratio']}x after the restart")
    return out


#: What may not be worse in a later game of a series than in its first.
SERIES_COUNTS = ("rejected", "deadlines_missed", "late_bids", "late_actions", "ticks_unseen", "fallbacks", "exceptions",
                 "uncertain_writes", "http_429", "withheld_stale", "skipped_unaffordable")


def series_findings(rows: list[dict[str, Any]]) -> list[str]:
    """One seat through the games of a series, in order: what a later game has that the first had
    not. The counters must not grow; the slowest decision and the answer times are compared with
    room for noise (half as long again, and at least 20 ms more), because a process that carries
    more and more state gets slower before it gets wrong."""
    out: list[str] = []
    if len(rows) < 2:
        return out
    first = rows[0]

    def lag(m: dict[str, Any]) -> float | None:
        return (m.get("action_lag_ms") or {}).get("p99")

    for k, m in enumerate(rows[1:], start=2):
        worse = [f"{key} {m.get(key) or 0} (game 1: {first.get(key) or 0})" for key in SERIES_COUNTS
                 if (m.get(key) or 0) > (first.get(key) or 0)]
        a, b = lag(first), lag(m)
        if a is not None and b is not None and b > max(1.5 * a, a + 20):
            worse.append(f"answer p99 {round(b)} ms (game 1: {round(a)})")
        if first.get("stores") and m.get("stores") == 0:
            worse.append("no store")
        seen = m.get("first_seen")
        if seen is None:
            worse.append("the game was never discovered by the process")
        if worse:
            out.append(f"game {k}: " + ", ".join(worse))
    return out


HEADER = (f"{'match':22s} {'g':>1s} {'who':22s} {'rank':>4s} {'score':>9s} {'st':>2s} | {'rej':>3s} {'dl':>3s} {'bid':>3s} "
          f"{'late':>4s} {'unsn':>4s} {'fb':>3s} {'exc':>3s} {'unc':>3s} {'429':>3s} | {'signed':>6s} {'live':>4s} "
          f"{'lag p99':>7s} {'dec ms':>6s} {'recon':>5s}")
LEGEND = ("rej rejected actions · dl actions that missed the tick deadline · bid decisive bids that arrived late · "
          "late answers after the next tick · unsn ticks never seen · fb fallbacks · exc exceptions · unc uncertain "
          "writes · signed/live contracts in the game / most at once (limits 5000 / 256) · lag p99 ms from the tick "
          "event to the answer · dec ms longest decision of the process so far · recon stream connections in the game")


def line(match_id: str, game: dict[str, Any], m: dict[str, Any]) -> str:
    lag = m["action_lag_ms"]["p99"]
    c = m.get("counters") or m.get("summary_counters") or {}
    who = FOCUS if m["entry"] == FOCUS else m["display"]
    return (f"{match_id[-22:]:22s} {game['round']:1d} {who[:22]:22s} {m['rank'] or 0:4d} {m['score'] or 0:9d} "
            f"{m['stores'] if m['stores'] is not None else 0:2d} | {m['rejected']:3d} {m['deadlines_missed']:3d} "
            f"{m['late_bids']:3d} {m['late_actions']:4d} {m['ticks_unseen']:4d} {m['fallbacks']:3d} {m['exceptions']:3d} "
            f"{m['uncertain_writes']:3d} {m['http_429']:3d} | {m.get('contracts_signed') or 0:6d} "
            f"{m.get('contracts_peak_live') or 0:4d} {lag if lag is None else round(lag):>7} "
            f"{c.get('decision_ms_max', '-'):>6} {m['reconnects']:5d}"
            + ("   <- " + "; ".join(m["findings"]) if m["findings"] else ""))


def path_table(m: dict[str, Any], ticks: list[int]) -> str:
    p = m["path"]
    rows = [f"      {'tick':>4s} {'score':>9s} {'cash':>8s} {'live':>4s} {'units':>5s} {'ord':>3s} {'can':>3s} {'stock':>5s} "
            f"{'sold':>5s} {'want':>5s}  price / rating"]
    prev = 0
    for k in ticks:
        if k >= len(p["score"]):
            break
        stores = "  ".join(f"{pr[k]}/{ra[k]:.2f}" for pr, ra in zip(p["price"], p["rating"], strict=True))
        rows.append(f"      {k:4d} {p['score'][k]:9d} {p['balance'][k]:8d} {p['live'][k]:4d} {p['live_qty'][k]:5d} "
                    f"{sum(p['orders'][prev:k + 1]):3d} {sum(p['cancels'][prev:k + 1]):3d} {p['stock'][k]:5d} "
                    f"{p['sold'][k]:5d} {p['willing'][k]:5d}  {stores}")
        prev = k + 1
    return "\n".join(rows)


def main() -> int:
    ap = argparse.ArgumentParser(description="Live validation of a strategy on the local game server")
    ap.add_argument("--focus", default='{"kind": "spicebot", "strategy": "apex_predator"}', help="the bot under test (arena spec, JSON)")
    ap.add_argument("--field", default="arena20", help=f"rivals: one of {', '.join(FIELDS)}")
    ap.add_argument("--format", default="sunday-seq", help="comma-separated: sunday-seq, generated-par, default-seq, ...")
    ap.add_argument("--matches", type=int, default=1, help="matches per format")
    ap.add_argument("--rounds", type=int, default=1, help="consecutive games per match")
    ap.add_argument("--keep", action="store_true", help="every bot process plays all the games of its match")
    ap.add_argument("--new-names", action="store_true", help="give every game of a match its own name (default: the same)")
    ap.add_argument("--lobby-s", type=float, default=6.0, help="lobby before the auction of games 2.. of a kept series")
    ap.add_argument("--ticks", type=int, default=500)
    ap.add_argument("--tick-ms", type=int, default=500)
    ap.add_argument("--round-s", type=int, default=2, help="auction round, seconds (10 on the practice server)")
    ap.add_argument("--restart-at", type=int, default=None, help="kill the focus process at this tick of game 1")
    ap.add_argument("--down-s", type=float, default=3.0)
    ap.add_argument("--stall-at", default="", help="ticks of game 1 at which the server is frozen, comma-separated")
    ap.add_argument("--stall-s", type=float, default=2.5)
    ap.add_argument("--stream-lifetime-s", type=float, default=None, help="server closes every stream after this long")
    ap.add_argument("--pair-seed", default="", help="map and rivals' random choices from this seed: the same games for every focus bot")
    ap.add_argument("--outage", default="", help="aN:S or tN:S: the focus bot loses the server for S s, N s into the auction or at tick N of game 1")
    ap.add_argument("--watch", default="", help="rivals to report as well (names or labels, comma-separated)")
    ap.add_argument("--path", default="", help="ticks of the watched bots' path to print, e.g. 0,20,40,60,80,90,100,120,150")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--heap-mb", type=int, default=512)
    ap.add_argument("--tag", default="", help="name of the run (default: the time)")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    focus = json.loads(args.focus)
    if args.field not in FIELDS:
        raise SystemExit(f"unknown field {args.field!r}: one of {', '.join(FIELDS)}")
    roster = [{**focus, "label": FOCUS}, *FIELDS[args.field]]
    strategy = dict(base_settings().strategy)
    for entry in roster:
        validate_spec(entry, strategy)
    run_id = args.tag or time.strftime("%Y%m%d-%H%M%S")
    out_dir = Path(args.out) if args.out else VAR / "apex" / "live" / run_id
    out_dir.mkdir(parents=True, exist_ok=True)
    watch = [w for w in args.watch.split(",") if w]
    path_ticks = [int(x) for x in args.path.split(",") if x]

    # Every bot keeps a journal (the counters below are read from it); kept bots never stop by themselves.
    os.environ["ARENA_JOURNAL"] = "1"
    os.environ["ARENA_FOREVER"] = "1" if args.keep else "0"
    if args.stream_lifetime_s:
        os.environ["SECURITY_STREAM_LIFETIME_MS"] = str(int(args.stream_lifetime_s * 1000))
    server = lab.LabServer(args.port, out_dir / "server" / f"server-{args.port}.log", lab.find_java(), args.heap_mb)
    records: list[dict[str, Any]] = []
    print(f"run {run_id}: focus {dumps(focus)} in {args.field}; output in {out_dir}", flush=True)
    try:
        server.start()
        (out_dir / "server" / "server.pid").write_text(str(server.proc.pid if server.proc else ""), encoding="utf-8")
        print(f"game server on port {args.port}, pid {server.proc.pid if server.proc else '?'}", flush=True)
        print(HEADER, flush=True)
        n = 0
        for fmt in args.format.split(","):
            for _ in range(args.matches):
                n += 1
                params = merged_params({**parse_format(fmt), "playingTicks": args.ticks, "tickIntervalMs": args.tick_ms,
                                        "auctionRoundDurationSeconds": args.round_s, "announceLength": False})
                first = n == 1
                job = {
                    # the last four characters tag the team names, which must be unique on a server
                    "match_id": f"{run_id}-{fmt}-m{n:02d}", "format": fmt, "field": args.field, "roster": roster,
                    "params": params, "rounds": args.rounds, "keep": args.keep, "lobby_s": args.lobby_s,
                    "same_name": not args.new_names, "watch": watch,
                    "restart": {"tick": args.restart_at, "down_s": args.down_s} if args.restart_at is not None and first else None,
                    "stalls": [int(x) for x in args.stall_at.split(",") if x] if first else [], "stall_s": args.stall_s,
                    "outage": parse_outage(args.outage) if args.outage and first else None,
                    "pair_seed": f"{args.pair_seed}/{fmt}/m{n:02d}" if args.pair_seed else None,
                }
                try:
                    record = play(job, server, out_dir)
                except Exception as exc:
                    record = {"match_id": job["match_id"], "format": fmt, "status": "error", "games": [],
                              "error": f"{type(exc).__name__}: {exc}", "trace": traceback.format_exc(limit=8)}
                records.append(record)
                if record.get("error"):
                    print(f"{job['match_id']}: {record['status']}: {record['error']}", flush=True)
                for inc in record.get("incidents") or []:
                    print(f"  incident: {dumps(inc)}", flush=True)
                for game in record["games"]:
                    for m in game["seats"].values():
                        if m["entry"] == FOCUS or "path" in m:
                            print(line(job["match_id"], game, m), flush=True)
                            if m.get("restart"):
                                print(f"      restart: {dumps(m['restart'])}", flush=True)
                            if path_ticks and "path" in m:
                                print(path_table(m, path_ticks), flush=True)
                    for problem in game["problems"]:
                        print(f"  game {game['round']}: {problem}", flush=True)
                    gaps = (game.get("xray") or {}).get("tick_gap_ms") or {}
                    p95 = gaps.get("p95")
                    print(f"  game {game['round']}: replay {'agrees with' if (game.get('xray') or {}).get('verified') else 'DIFFERS from'} "
                          f"the server; server ticks median {gaps.get('median')} ms, p95 {p95 if p95 is None else round(p95)}, "
                          f"max {gaps.get('max')}, late {gaps.get('late')}/{gaps.get('ticks')}; lobby {game.get('lobby_ready')}",
                          flush=True)
                # A series: what is worse in a later game than in the first, for every seat of ours shown.
                by_seat: dict[str, list[dict[str, Any]]] = {}
                for game in record["games"]:
                    for name, m in game["seats"].items():
                        if m["entry"] == FOCUS or "path" in m:
                            by_seat.setdefault(name, []).append(m)
                record["series_findings"] = {name: series_findings(rows) for name, rows in by_seat.items()}
                for name, found in record["series_findings"].items():
                    for text in found:
                        print(f"  series, {name}: {text}", flush=True)
                if len(record["games"]) > 1 and not any(record["series_findings"].values()):
                    print(f"  series: no counter is worse in games 2..{len(record['games'])} than in game 1", flush=True)
                lab._write_json(out_dir / "matches" / f"{job['match_id']}.json", record)
    finally:
        server.stop()
        print("game server stopped", flush=True)

    focus_rows = [m for r in records for g in r["games"] for m in g["seats"].values() if m["entry"] == FOCUS]
    summary: dict[str, Any] = {"run": run_id, "focus": focus, "field": args.field, "games": len(focus_rows)}
    if focus_rows:
        for key in ("rejected", "deadlines_missed", "late_bids", "late_actions", "ticks_unseen", "fallbacks",
                    "exceptions", "uncertain_writes", "http_429", "withheld_stale"):
            summary[key] = sum(m[key] for m in focus_rows)
        summary["rank_mean"] = round(statistics.fmean(m["rank"] for m in focus_rows if m["rank"]), 2)
        summary["score_mean"] = round(statistics.fmean(m["score"] for m in focus_rows if m["score"] is not None))
        summary["contracts_signed_max"] = max((m.get("contracts_signed") or 0) for m in focus_rows)
        summary["contracts_peak_live_max"] = max((m.get("contracts_peak_live") or 0) for m in focus_rows)
        summary["games_with_findings"] = sum(1 for m in focus_rows if m["findings"])
        summary["series_findings"] = sum(len(v) for r in records for v in (r.get("series_findings") or {}).values())
        summary["invalid_games"] = sum(1 for r in records for g in r["games"] if g["problems"])
    print(LEGEND)
    print("TOTAL " + dumps(summary))
    lab._write_json(out_dir / "report.json", {"summary": summary, "args": vars(args), "matches": [r["match_id"] for r in records]})
    print(f"details: {out_dir}/matches/*.json")
    failed = any(r.get("error") for r in records) or not focus_rows
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
