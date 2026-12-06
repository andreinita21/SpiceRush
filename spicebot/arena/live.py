"""Live mode: a 1:1 match on the organizers' own game server, running locally.

Every bot is a separate process that talks to the server only through the public API (HTTP and
SSE), with the same runtime SpiceBot uses on competition day. The arena plays the organizer: it
creates the teams, the map and the game, starts the auction and reads the results, exactly as the
admin pages do. A series of rounds shares one competition label, so the server itself computes the
combined standings (worst classification first, then total score).
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
import time
import traceback
import unicodedata
import urllib.parse
from pathlib import Path
from typing import Any

import httpx

from arena.core import (
    PROJECT,
    REPO,
    VAR,
    base_settings,
    dumps,
    make_map,
    map_for_upload,
    map_summary,
    merged_params,
    server_game_fields,
    validate_spec,
)
from arena.fastsim import expand_roster
from spicebot.tools.local_organizer import ADMIN_SECRET, Organizer

DEFAULT_PORT = 8080

JAR = REPO / "game-server" / "target" / "retail-sim-0.0.1-SNAPSHOT.jar"
IS_WINDOWS = os.name == "nt"


def _kill_tree(proc: subprocess.Popen[Any]) -> None:
    if proc.poll() is not None:
        return
    if IS_WINDOWS:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, check=False)
    else:
        proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()


def organizer_for(url: str) -> Organizer:
    """The admin helper of the bot's tooling, pointed at ``url`` (it defaults to port 8080)."""
    org = Organizer()
    org._http.close()
    org._http = httpx.Client(base_url=url, headers={"X-Admin-Secret": ADMIN_SECRET}, timeout=15.0)
    return org


class GameServer:
    """One instance of the organizers' server (local profile: in-memory database, demo admin
    secret). Several can run side by side on different ports; each has its own database, so each is
    a separate competition world."""

    def __init__(self, port: int = DEFAULT_PORT, heap_mb: int | None = None) -> None:
        self.port = port
        self.url = f"http://127.0.0.1:{port}"
        self.heap_mb = heap_mb
        self.proc: subprocess.Popen[Any] | None = None
        self.log_path = VAR / "server" / f"game-server-{port}.out.log"
        self.starting = False
        self.error: str | None = None

    def healthy(self) -> bool:
        # A short connect timeout: on Windows a refused connection to a closed local port is retried
        # for about 2 s, which made every status read slow while servers were down.
        try:
            return httpx.get(f"{self.url}/health", timeout=httpx.Timeout(2.0, connect=0.5)).status_code == 200
        except httpx.HTTPError:
            return False

    def state(self, probe: bool = True) -> dict[str, Any]:
        managed = self.proc is not None and self.proc.poll() is None
        return {
            "url": self.url,
            "running": self.healthy() if probe or managed else False,
            "managed": managed,
            "starting": self.starting,
            "jar": JAR.exists(),
            "error": self.error,
        }

    def start(self, wait_s: float = 120.0) -> None:
        if self.healthy():
            return
        if not JAR.exists():
            raise RuntimeError(
                f"Lipsește {JAR.name}. Construiește-l o dată: cd game-server && mvn -q -DskipTests package"
            )
        self.starting, self.error = True, None
        try:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            log = self.log_path.open("w", encoding="utf-8")
            flags = subprocess.CREATE_NEW_PROCESS_GROUP if IS_WINDOWS else 0  # type: ignore[attr-defined]
            jvm = ["java"]
            if self.heap_mb:
                jvm += [f"-Xmx{self.heap_mb}m", "-XX:+UseSerialGC", "-XX:TieredStopAtLevel=1"]
            self.proc = subprocess.Popen(
                [*jvm, "-jar", str(JAR), "--spring.profiles.active=local",
                 f"--server.port={self.port}", f"--management.server.port={self.port}",
                 f"--logging.file.name=logs/game-server-{self.port}.log"],
                cwd=self.log_path.parent, stdout=log, stderr=subprocess.STDOUT, creationflags=flags,
            )
            deadline = time.time() + wait_s
            while time.time() < deadline:
                if self.proc.poll() is not None:
                    raise RuntimeError(f"serverul s-a oprit la pornire; vezi {self.log_path}")
                if self.healthy():
                    return
                time.sleep(0.5)
            raise RuntimeError(f"serverul nu a răspuns în {wait_s:.0f} s; vezi {self.log_path}")
        except Exception as exc:
            self.error = str(exc)
            raise
        finally:
            self.starting = False

    def stop(self) -> None:
        if self.proc is not None:
            _kill_tree(self.proc)
            self.proc = None


def _team_name(label: str, used: set[str], tag: str) -> str:
    """A name the server accepts (<= 40 chars, unique for ever in this server's life)."""
    ascii_label = unicodedata.normalize("NFKD", label).encode("ascii", "ignore").decode()
    ascii_label = re.sub(r"[^A-Za-z0-9 #+._-]", "", ascii_label).strip() or "bot"
    base = f"{ascii_label[:30]} ~{tag}"
    name, n = base, 2
    while name.lower() in used:
        name, n = f"{ascii_label[:27]} {n} ~{tag}", n + 1
    used.add(name.lower())
    return name


class LiveMatch:
    """A series of rounds on the local server, run in a background thread."""

    def __init__(self, match_id: str, roster: list[dict[str, Any]], params: dict[str, Any], rounds: int,
                 server: GameServer) -> None:
        self.id = match_id
        self.roster = roster
        self.params = merged_params(params)
        self.rounds = max(1, int(rounds))
        self.server = server
        self.dir = VAR / "live" / match_id
        self.status = "starting"
        self.error: str | None = None
        self.round = 0
        self.phase = "—"
        self.tick = 0
        self.game_id: int | None = None
        self.seats: list[dict[str, Any]] = []
        self.standings: list[dict[str, Any]] = []
        self.history: dict[str, list[list[float]]] = {}
        self.owned: dict[str, list[str]] = {}
        self.connected: dict[str, bool] = {}
        self.round_results: list[dict[str, Any]] = []
        self.combined: dict[str, Any] | None = None
        self.log: list[str] = []
        self.map: dict[str, Any] | None = None
        self.started = time.time()
        self.finished: float | None = None
        self._stop = False
        self._procs: list[tuple[dict[str, Any], subprocess.Popen[Any]]] = []
        self._admin = httpx.Client(base_url=server.url, headers={"X-Admin-Secret": ADMIN_SECRET}, timeout=5.0)

    # ------------------------------------------------------------------ helpers

    def say(self, text: str) -> None:
        self.log.append(f"{time.strftime('%H:%M:%S')}  {text}")
        self.log = self.log[-300:]

    def stop(self) -> None:
        self._stop = True

    def _get(self, path: str, key: str | None = None) -> Any:
        headers = {"X-Api-Key": key} if key else None
        r = self._admin.get(path, headers=headers) if headers else self._admin.get(path)
        r.raise_for_status()
        return r.json()

    def _spawn(self, seat: dict[str, Any], round_no: int) -> subprocess.Popen[Any]:
        workdir = self.dir / f"round{round_no}" / re.sub(r"[^A-Za-z0-9_-]", "_", seat["name"])
        workdir.mkdir(parents=True, exist_ok=True)
        env = {k: v for k, v in os.environ.items() if not k.startswith("SPICEBOT_")}
        env.update({
            "SPICEBOT_PROFILE": "development",
            "SPICEBOT_URL": self.server.url,
            "SPICEBOT_API_KEY": seat["key"],
            "SPICEBOT_RUNTIME__VAR_DIR": str(workdir),
            "PYTHONIOENCODING": "utf-8",
        })
        if self.params.get("announceLength"):
            env["SPICEBOT_OVERRIDES__PLAYING_TICKS"] = str(int(self.params["playingTicks"]))
        out = (workdir / "stdout.log").open("w", encoding="utf-8")
        err = (workdir / "stderr.log").open("w", encoding="utf-8")
        flags = subprocess.CREATE_NEW_PROCESS_GROUP if IS_WINDOWS else 0  # type: ignore[attr-defined]
        return subprocess.Popen(
            [sys.executable, "-m", "arena.live_runner", dumps(seat["spec"])],
            cwd=PROJECT, env=env, stdout=out, stderr=err, creationflags=flags,
        )

    def _stop_procs(self) -> None:
        for _, p in self._procs:
            _kill_tree(p)
        self._procs = []

    # ------------------------------------------------------------------ monitoring

    def _poll(self) -> None:
        try:
            lobby = self._get("/admin/lobby")
            self.phase = lobby.get("phase") or self.phase
            names = {s["name"] for s in self.seats}
            for t in lobby.get("teams", []):
                if t["name"] in names:
                    self.owned[t["name"]] = [s["name"] for s in t.get("stores", [])]
                    self.connected[t["name"]] = bool(t.get("connected"))
        except httpx.HTTPError:
            pass
        try:
            status = self._get("/admin/status")
            self.tick = int(status.get("tick") or 0)
        except httpx.HTTPError:
            pass
        try:
            board = self._get("/leaderboard", key=self.seats[0]["key"])
        except httpx.HTTPError:
            return
        by_name = {s["name"]: s for s in self.seats}
        rows = []
        for row in board:
            seat = by_name.get(row.get("teamName"))
            if seat is None:
                continue
            rows.append({
                "team": seat["name"], "entry": seat["entry"], "display": seat["team"],
                "score": row.get("score", 0), "balance": row.get("balance", 0),
                "revenue": row.get("totalRevenue", 0), "classification": row.get("classificationStatus"),
                "stores": len(self.owned.get(seat["name"], [])),
                "connected": self.connected.get(seat["name"], False),
            })
        rows.sort(key=lambda r: -r["score"])
        self.standings = rows
        if self.phase == "PLAYING" or (self.phase == "FINISHED" and self.tick):
            for r in rows:
                series = self.history.setdefault(r["team"], [])
                if not series or series[-1][0] != self.tick:
                    series.append([self.tick, r["score"]])

    # ------------------------------------------------------------------ the match

    def run(self) -> None:
        try:
            self._run()
            if self.status not in ("stopped", "error"):
                self.status = "done"
        except Exception as exc:
            self.status = "error"
            self.error = f"{type(exc).__name__}: {exc}"
            self.say(f"EROARE: {exc}")
            (self.dir / "error.txt").parent.mkdir(parents=True, exist_ok=True)
            (self.dir / "error.txt").write_text(traceback.format_exc(), encoding="utf-8")
        finally:
            self._stop_procs()
            self.finished = time.time()
            self._save()
            self._admin.close()

    def _run(self) -> None:
        strategy = dict(base_settings().strategy)
        for entry in self.roster:
            validate_spec(entry, strategy)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.status = "server"
        self.say("pornesc / verific serverul oficial de joc")
        self.server.start()

        org = organizer_for(self.server.url)
        try:
            org.stop_running_games()
            seats = expand_roster(self.roster)
            used: set[str] = set()
            tag = self.id[-4:]
            for s in seats:
                s["name"] = _team_name(s["team"], used, tag)
            created = org._call("POST", "/admin/teams/named-bulk", json={"names": [s["name"] for s in seats]})
            by_name = {c["name"]: c for c in created}
            for s in seats:
                s["id"], s["key"] = by_name[s["name"]]["id"], by_name[s["name"]]["apiKey"]
            self.seats = seats
            self.say(f"{len(seats)} echipe create")

            map_id = None
            if self.params["map"] == "default":
                self.map = {"name": "Default", "zones": 8, "stores": 24, "suppliers": 7}
            else:
                # A subclass may give the map its own seed, so that two matches can play the same map.
                game_map = make_map(self.params, len(seats), getattr(self, "map_seed", None) or f"{self.id}/map")
                map_id = org.upload_map(**map_for_upload(game_map))
                self.map = {"name": f"generată ({len(seats)} echipe)", **map_summary(game_map)}
                self.say(f"hartă generată încărcată: {self.map['stores']} magazine, {self.map['zones']} zone")

            label = f"arena-{self.id}"
            for round_no in range(1, self.rounds + 1):
                if self._stop:
                    self.status = "stopped"
                    return
                self.round = round_no
                self.history, self.owned, self.tick, self.phase = {}, {}, 0, "LOBBY"
                self._play_round(org, round_no, label, map_id)
            try:
                self.combined = org._call("GET", f"/admin/competitions/{urllib.parse.quote(label, safe='')}/classification")
            except RuntimeError as exc:
                self.say(f"clasamentul combinat nu a putut fi citit: {exc}")
        finally:
            org.close()

    def _play_round(self, org: Organizer, round_no: int, label: str, map_id: int | None) -> None:
        p = self.params
        self.status = "lobby"
        game_id = org.new_game(
            [s["id"] for s in self.seats], map_id=map_id,
            playing_ticks=int(p["playingTicks"]), tick_interval_ms=int(p["tickIntervalMs"]),
            auction_round_s=int(p["auctionRoundDurationSeconds"]), starting_balance=int(p["startingBalance"]),
            competitionLabel=label, **server_game_fields(p),
        )
        self.game_id = game_id
        self.say(f"runda {round_no}/{self.rounds}: jocul {game_id} publicat; pornesc {len(self.seats)} boți")
        self._procs = [(s, self._spawn(s, round_no)) for s in self.seats]

        deadline = time.time() + 45
        while time.time() < deadline and not self._stop:
            self._poll()
            ready = sum(1 for s in self.seats if self.connected.get(s["name"]))
            if ready == len(self.seats):
                break
            time.sleep(0.5)
        ready = sum(1 for s in self.seats if self.connected.get(s["name"]))
        self.say(f"conectați în lobby: {ready}/{len(self.seats)}")
        time.sleep(1.0)  # identification settles, as in a real lobby
        org.start_auction(game_id)
        self.status = "auction"
        self.say("licitația a pornit")

        # The round lasts as long as the server needs. A loaded machine (several servers and dozens
        # of bots) ticks slower than tickIntervalMs, so there is no fixed time budget: the round is
        # watched until FINISHED, and only a game that stops moving altogether is given up on.
        tick_s = int(p["tickIntervalMs"]) / 1000
        stores = int((self.map or {}).get("stores", 24))
        nominal_s = stores * (int(p["auctionRoundDurationSeconds"]) + 1.5) + int(p["playingTicks"]) * tick_s
        stall_s = max(120.0, 40 * tick_s, 6 * (int(p["auctionRoundDurationSeconds"]) + 1.5))
        hard_cap_s = 6 * nominal_s + 600
        started = time.time()
        playing_since: float | None = None
        last_phase = None
        progress, progress_at = None, time.time()
        finished = False
        gave_up = None
        while not self._stop:
            self._poll()
            now = time.time()
            if self.phase != last_phase:
                last_phase = self.phase
                if self.phase == "PLAYING":
                    playing_since = now
                    self.status = "playing"
                    owned = sum(1 for s in self.seats if self.owned.get(s["name"]))
                    self.say(f"PLAYING: {owned}/{len(self.seats)} echipe au magazin")
            if self.phase == "FINISHED" and self.tick > 0:
                finished = True
                break
            mark = (self.phase, self.tick, sum(len(v) for v in self.owned.values()))
            if mark != progress:
                progress, progress_at = mark, now
            elif now - progress_at > stall_s:
                gave_up = f"jocul nu a mai avansat de {stall_s:.0f} s (faza {self.phase}, tick {self.tick})"
                break
            if now - started > hard_cap_s:
                gave_up = f"runda a depășit {hard_cap_s / 60:.0f} min (faza {self.phase}, tick {self.tick})"
                break
            time.sleep(min(1.0, max(0.25, tick_s / 2)))
        if finished and playing_since is not None:
            real_ms = (time.time() - playing_since) * 1000 / max(1, int(p["playingTicks"]))
            slow = real_ms > 1.5 * int(p["tickIntervalMs"])
            self.say(f"tick real ~{real_ms:.0f} ms (setat {int(p['tickIntervalMs'])} ms)"
                     + ("; serverul a mers mai încet decât setarea (se întâmplă de la runda 2, chiar cu un singur meci)" if slow else ""))
        if self._stop or gave_up:
            try:
                org.cancel(game_id)  # never leave a running game behind: the next round could not start
            except RuntimeError:
                pass
            self._stop_procs()
            if self._stop:
                self.status = "stopped"
                self.say("oprit de utilizator; jocul a fost anulat")
                return
            raise RuntimeError(f"runda {round_no}: {gave_up}; jocul a fost anulat")

        results = None
        for _ in range(30):
            try:
                results = org.results(game_id)
                if results.get("resultsAvailable"):
                    break
            except RuntimeError:
                pass
            time.sleep(1.0)
        # With lifecycle.forever off, each bot ends by itself after FINISHED and writes its summary.
        wait_until = time.time() + 15
        while time.time() < wait_until and any(proc.poll() is None for _, proc in self._procs):
            time.sleep(0.5)
        self._stop_procs()
        by_name = {s["name"]: s for s in self.seats}
        standings = []
        lobby_class = {}
        try:
            for t in self._get("/admin/lobby").get("teams", []):
                lobby_class[t["name"]] = t.get("classificationStatus")
        except httpx.HTTPError:
            pass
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
        summaries = {}
        for s in self.seats:
            path = self.dir / f"round{round_no}" / re.sub(r"[^A-Za-z0-9_-]", "_", s["name"]) / "summary.json"
            try:
                counters = json.loads(path.read_text(encoding="utf-8")).get("counters", {})
            except (OSError, ValueError):
                continue
            summaries[s["name"]] = {k: counters.get(k) for k in (
                "actions_sent", "actions_rejected", "deadlines_missed", "uncertain_writes",
                "agent_errors", "strategy_fallbacks", "bids_accepted", "decision_ms_max")}
        self.round_results.append({
            "round": round_no, "game_id": game_id, "standings": standings,
            "history": self.history, "summaries": summaries,
        })
        winner = standings[0]["display"] if standings else "?"
        self.say(f"runda {round_no} terminată; câștigă {winner}")

    # ------------------------------------------------------------------ reporting

    def state(self) -> dict[str, Any]:
        return {
            "id": self.id, "mode": "live", "status": self.status, "error": self.error,
            "round": self.round, "rounds": self.rounds, "phase": self.phase, "tick": self.tick,
            "game_id": self.game_id, "params": self.params, "roster": self.roster, "map": self.map,
            "seats": [{k: s[k] for k in ("name", "team", "entry")} for s in self.seats if "name" in s],
            "standings": self.standings, "history": self.history, "owned": self.owned,
            "round_results": self.round_results, "combined": self.combined,
            "log": self.log[-80:],
            "elapsed_s": round((self.finished or time.time()) - self.started, 1),
        }

    def _save(self) -> None:
        try:
            self.dir.mkdir(parents=True, exist_ok=True)
            (self.dir / "report.json").write_text(dumps(self.state()), encoding="utf-8")
        except OSError:
            pass


def server_dir() -> Path:
    return VAR / "server"
