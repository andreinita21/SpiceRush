"""Remote launcher: run SpiceBot (any strategy, enhanced_v2 by default) against a real server,
from a small local web page.

    .venv/bin/python -m arena.remote                    (macOS / Linux)
    .venv\\Scripts\\python.exe -m arena.remote           (Windows)

then open the address it prints (http://127.0.0.1:8790, or the next free port). It binds to
127.0.0.1 only.

The page takes the server URL, the team's API key and the strategy, checks the key with two reads
(GET /teams/me and GET /game/state), and starts the real bot (`spicebot run`, profile production)
as a child process. The page follows the bot from its own journal and log.

Data collection (on by default, "Colectează date" on the page): while the bot runs, a sampler reads
GET /leaderboard and GET /game/state every ``SAMPLE_S`` seconds and GET /game/map once per game, and
appends them to <run>/snapshots.jsonl: every team's score, cash and revenue, every store's owner and
rating, the zones and their populations, over the whole game. Two reads every 20 s against a budget
of about 40 requests per second; reads only, never a write.

The API key stays in this process's memory and in the bot's environment. It is never written to
disk by this launcher, never sent back to the page, and the bot redacts it from its logs.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from collections import deque
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from arena.core import ARENA_DIR, PROJECT
from spicebot.sim.opponents import all_opponents

STATIC = ARENA_DIR / "static"
RUNS = PROJECT / "var" / "remote"
STRATEGIES = ("apex_444", "4:44_comeback", "apex_predator", "enhanced_v3", "enhanced_v2", "adaptive", "gemini-carbon")
#: Arena opponents that can be run on the real server too (through arena/live_runner.py): the bots
#: written from the plans of OpenAI models (E40), the Opus rivals, the arena's challengers and the
#: rivals modelled on the practice exports.
OPPONENTS = tuple(all_opponents(("openai_plans", "opus", "challengers", "observed")))
#: The unofficial practice server the teams run among themselves (not the organizers' server,
#: whose URL and keys arrive on Sunday morning). Any other URL can be typed on the page.
DEFAULT_URL = "https://sap-hackathon-2026.durlea.com"
SAMPLE_S = 20.0
DEFAULT_STRATEGY = "4:44_comeback"  # --strategy changes it for one launcher (two launchers, two bots)


def _clean_url(url: str) -> str:
    url = (url or "").strip().rstrip("/")
    if not url.startswith(("http://", "https://")):
        raise ValueError("URL-ul trebuie să înceapă cu http:// sau https://")
    return url


def _get(url: str, path: str, key: str, timeout: float = 8.0) -> tuple[int, Any]:
    # The competition server sits behind Cloudflare, which refuses urllib's default client name
    # (HTTP 403, error 1010): every snapshot of the first collected match was a 403 (6 December).
    headers = {"X-Api-Key": key, "Accept": "application/json", "User-Agent": "spicebot-arena"}
    req = urllib.request.Request(url + path, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read().decode("utf-8", "replace")
            return r.status, json.loads(body) if body else None
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(body)
        except ValueError:
            return e.code, body[:300]


class Launcher:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.proc: subprocess.Popen[bytes] | None = None
        self.run_dir: Path | None = None
        self.meta: dict[str, Any] = {}
        self.team: str | None = None
        self._key: str | None = None  # memory only, for the sampler
        self._url: str | None = None
        self._sampler: threading.Thread | None = None
        self._stop_sampling = threading.Event()
        self.samples = 0
        self.sample_errors = 0

    # ---------------------------------------------------------------- actions

    def check(self, body: dict[str, Any]) -> dict[str, Any]:
        url, key = _clean_url(body.get("url", "")), (body.get("key") or "").strip()
        if not key:
            raise ValueError("lipsește cheia API")
        out: dict[str, Any] = {"url": url}
        status, me = _get(url, "/teams/me", key)
        out["me_status"] = status
        if status == 200 and isinstance(me, dict):
            data = me.get("data", me)
            out["team"] = data.get("teamName") or data.get("name")
            out["display"] = data.get("displayName")
            out["balance"] = data.get("balance")
            self.team = out["team"]
        else:
            out["error"] = f"GET /teams/me: {status} {me if isinstance(me, str) else json.dumps(me)[:300]}"
            return out
        status, state = _get(url, "/game/state", key)
        out["state_status"] = status
        if status == 200 and isinstance(state, dict):
            data = state.get("data", state)
            out["phase"] = data.get("phase")
            out["tick"] = data.get("currentTick", data.get("tick"))
            out["stores"] = len(data.get("stores") or [])
            out["teams"] = len(data.get("lobbyTeams") or data.get("teams") or [])
        return out

    def start(self, body: dict[str, Any]) -> dict[str, Any]:
        url, key = _clean_url(body.get("url", "")), (body.get("key") or "").strip()
        strategy = body.get("strategy") or DEFAULT_STRATEGY
        if not key:
            raise ValueError("lipsește cheia API")
        if strategy not in STRATEGIES and strategy not in OPPONENTS:
            raise ValueError(f"strategie necunoscută: {strategy}")
        with self.lock:
            if self.proc is not None and self.proc.poll() is None:
                raise ValueError("botul rulează deja; oprește-l întâi")
            stamp = time.strftime("%Y%m%d-%H%M%S")
            # A folder name every system accepts (the strategy in use has a colon in its name).
            self.run_dir = RUNS / f"{stamp}-{re.sub(r'[^A-Za-z0-9._-]+', '_', strategy)}"
            self.run_dir.mkdir(parents=True, exist_ok=True)
            env = {
                **os.environ,
                "SPICEBOT_PROFILE": "production",
                "SPICEBOT_URL": url,
                "SPICEBOT_API_KEY": key,
                "SPICEBOT_STRATEGY__NAME": strategy,
                "SPICEBOT_RUNTIME__VAR_DIR": str(self.run_dir),
                "SPICEBOT_RUNTIME__LOG_FORMAT": "text",
                "PYTHONUNBUFFERED": "1",
            }
            if strategy in OPPONENTS:
                # An arena opponent with the real runtime, as in the arena's live matches.
                del env["SPICEBOT_STRATEGY__NAME"]
                env.update({"ARENA_LOG_FORMAT": "text", "ARENA_JOURNAL": "1", "ARENA_INSTANCE_LOCK": "1",
                            "ARENA_FOREVER": "0" if body.get("once") else "1"})
                cmd = [sys.executable, "-m", "arena.live_runner", json.dumps({"kind": "opponent", "name": strategy})]
            else:
                cmd = [sys.executable, "-m", "spicebot.cli", "run"]
                if body.get("once"):
                    cmd.append("--once")
            out = open(self.run_dir / "bot.out", "wb")  # noqa: SIM115 - the child keeps it open
            self.proc = subprocess.Popen(cmd, cwd=PROJECT, env=env, stdout=out, stderr=subprocess.STDOUT,
                                         start_new_session=True)
            self.meta = {"url": url, "strategy": strategy, "started": time.time(), "pid": self.proc.pid,
                         "once": bool(body.get("once")), "dir": str(self.run_dir.relative_to(PROJECT)),
                         "collect": body.get("collect", True) is not False}
            (self.run_dir / "meta.json").write_text(json.dumps(self.meta, indent=1), encoding="utf-8")
            if self.meta["collect"]:
                self._key, self._url = key, url
                self._stop_sampling.clear()
                self.samples = self.sample_errors = 0
                self._sampler = threading.Thread(target=self._sample_loop, args=(self.run_dir,), daemon=True)
                self._sampler.start()
        return self.status()

    def _sample_loop(self, run_dir: Path) -> None:
        """Read-only snapshots of the game while the bot runs (see the module docstring)."""
        out = run_dir / "snapshots.jsonl"
        last_game: Any = object()
        while not self._stop_sampling.is_set():
            proc = self.proc
            if proc is None or proc.poll() is not None or not self._key or not self._url:
                break
            rec: dict[str, Any] = {"t": time.time()}
            try:
                status, state = _get(self._url, "/game/state", self._key)
                rec["state_status"] = status
                if status == 200:
                    rec["state"] = state.get("data", state) if isinstance(state, dict) else state
                status, board = _get(self._url, "/leaderboard", self._key)
                rec["leaderboard_status"] = status
                if status == 200:
                    rec["leaderboard"] = board.get("data", board) if isinstance(board, dict) else board
                game = (rec.get("state") or {}).get("gameName") if isinstance(rec.get("state"), dict) else None
                if game != last_game and isinstance(rec.get("state"), dict):
                    status, gmap = _get(self._url, "/game/map", self._key)
                    rec["map_status"] = status
                    if status == 200:
                        rec["map"] = gmap.get("data", gmap) if isinstance(gmap, dict) else gmap
                    last_game = game
                self.samples += 1
            except (OSError, ValueError, urllib.error.URLError) as exc:
                rec["error"] = type(exc).__name__
                self.sample_errors += 1
            with out.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec, default=str) + "\n")
            self._stop_sampling.wait(SAMPLE_S)

    def stop(self) -> dict[str, Any]:
        with self.lock:
            proc = self.proc
        self._stop_sampling.set()
        self._key = None
        if proc is not None and proc.poll() is None:
            proc.send_signal(signal.SIGINT)  # the bot stops cleanly on Ctrl+C
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proc.terminate()
        return self.status()

    # ---------------------------------------------------------------- what the bot wrote

    def _journal(self) -> dict[str, Any]:
        out: dict[str, Any] = {"bids": [], "rounds_won": [], "ticks": []}
        if self.run_dir is None:
            return out
        files = sorted((self.run_dir / "journal").glob("*.jsonl"))
        if not files:
            return out
        accepted = refused = 0
        auctions: dict[Any, dict[str, Any]] = {}
        for line in files[-1].read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                d = json.loads(line)
            except ValueError:
                continue
            kind = d.get("kind")
            if kind == "discovered":
                out["discovered"] = {k: d.get(k) for k in ("phase", "stores", "zones", "teams")}
            elif kind == "connected":
                out["connected"] = d.get("reason")
            elif kind == "auction":
                auctions[d.get("round_id")] = d
            elif kind == "bid":
                accepted += bool(d.get("accepted"))
                refused += not d.get("accepted")
                out["bids"].append({k: d.get(k) for k in ("store", "amount", "high_bid", "final", "accepted", "code")})
            elif kind == "tick":
                out["tick"] = d.get("tick")
                out["balance"] = d.get("balance")
                out["standings"] = d.get("standings")
                out["ticks"].append([d.get("tick"), d.get("balance")])
            elif kind == "game_finished":
                out.setdefault("finished", []).append({k: d.get(k) for k in ("game", "tick", "rank", "teams", "score",
                                                                            "classification", "top")})
            elif kind == "stopped":
                out["counters"] = d.get("counters")
        out["bids_accepted"], out["bids_refused"] = accepted, refused
        out["bids"] = out["bids"][-12:]
        closed = [a for a in auctions.values() if a.get("status") in ("CLOSED", "SETTLED", "FINISHED")]
        out["auction_rounds"] = len(auctions)
        out["auction_closed"] = len(closed)
        if self.team:
            out["rounds_won"] = [{"store": a.get("store"), "price": a.get("high")} for a in closed
                                 if a.get("leader") == self.team]
        out["ticks"] = out["ticks"][-600:]
        return out

    def _log_tail(self, n: int = 60) -> list[str]:
        if self.run_dir is None or not (self.run_dir / "bot.out").exists():
            return []
        lines = deque((self.run_dir / "bot.out").read_text(encoding="utf-8", errors="replace").splitlines(), maxlen=n)
        return list(lines)

    def status(self) -> dict[str, Any]:
        with self.lock:
            proc = self.proc
            running = proc is not None and proc.poll() is None
            return {
                "running": running,
                "exit_code": None if proc is None or running else proc.returncode,
                "meta": self.meta,
                "team": self.team,
                "journal": self._journal(),
                "log": self._log_tail(),
                "strategies": list(STRATEGIES),
                "opponents": list(OPPONENTS),
                "default_strategy": DEFAULT_STRATEGY,
                "samples": self.samples,
                "sample_errors": self.sample_errors,
                "default_url": DEFAULT_URL,
            }


LAUNCHER = Launcher()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args: Any) -> None:  # quiet: requests carry the key
        return

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj: Any, code: int = 200) -> None:
        self._send(code, json.dumps(obj, default=str).encode(), "application/json; charset=utf-8")

    def do_GET(self) -> None:
        if self.path in ("/", "/index.html"):
            self._send(200, (STATIC / "remote.html").read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/api/status":
            self._json(LAUNCHER.status())
        else:
            self._send(404, b"not found", "text/plain")

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
            if self.path == "/api/check":
                self._json(LAUNCHER.check(body))
            elif self.path == "/api/start":
                self._json(LAUNCHER.start(body))
            elif self.path == "/api/stop":
                self._json(LAUNCHER.stop())
            else:
                self._send(404, b"not found", "text/plain")
        except (ValueError, OSError, urllib.error.URLError) as exc:
            self._json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)


def main() -> int:
    global DEFAULT_STRATEGY
    ap = argparse.ArgumentParser(description="Run SpiceBot against a real server from a local page")
    ap.add_argument("--port", type=int, default=8790)
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--strategy", default=DEFAULT_STRATEGY, choices=STRATEGIES + OPPONENTS,
                    help="strategy preselected on this launcher's page (one launcher runs one bot)")
    args = ap.parse_args()
    DEFAULT_STRATEGY = args.strategy
    for port in range(args.port, args.port + 20):
        try:
            server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
            break
        except OSError:
            continue
    else:
        print("niciun port liber", file=sys.stderr)
        return 1
    url = f"http://127.0.0.1:{server.server_address[1]}"
    print(f"SpiceBot remote ({DEFAULT_STRATEGY}): {url}", flush=True)
    if not args.no_browser:
        threading.Timer(0.5, webbrowser.open, (url,)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        LAUNCHER.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
