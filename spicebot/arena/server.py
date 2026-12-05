"""The arena web app: a small local HTTP server (standard library only) and one HTML page.

    .venv\\Scripts\\python.exe -m arena.server          (Windows)
    .venv/bin/python -m arena.server                    (macOS / Linux)

then open the address it prints (http://127.0.0.1:8777, or the next free port). It binds to 127.0.0.1 only.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import threading
import time
import traceback
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from arena.core import ARENA_DIR, VAR, base_settings, catalog, dumps, validate_spec
from arena.campaign import Campaign
from arena.fastsim import SimJob
from arena.live import GameServer, LiveMatch

STATIC = ARENA_DIR / "static"


class Arena:
    def __init__(self) -> None:
        self.server = GameServer()
        self.sim: SimJob | None = None
        self.live: LiveMatch | None = None
        self.campaign: Campaign | None = None
        self.lock = threading.Lock()
        self._catalog: dict[str, Any] | None = None

    def catalog(self) -> dict[str, Any]:
        if self._catalog is None:
            self._catalog = catalog()
        return self._catalog

    @staticmethod
    def new_id() -> str:
        return time.strftime("%Y%m%d-%H%M%S")

    def _check(self, roster: list[dict[str, Any]]) -> None:
        if not roster:
            raise ValueError("lista de echipe e goală")
        strategy = dict(base_settings().strategy)
        for entry in roster:
            validate_spec(entry, strategy)

    def start_sim(self, body: dict[str, Any]) -> dict[str, Any]:
        with self.lock:
            if self.sim is not None and self.sim.status == "running":
                raise ValueError("un turneu rulează deja")
            roster = body.get("roster") or []
            self._check(roster)
            games = max(1, min(5000, int(body.get("games", 30))))
            series_len = max(1, int(body.get("series_len", 3)))
            workers = max(1, min(os.cpu_count() or 2, int(body.get("workers") or (os.cpu_count() or 2) - 1)))
            job = SimJob(self.new_id(), roster, body.get("params") or {}, games, series_len,
                         str(body.get("seed") or self.new_id()), workers)
            self.sim = job

            def run() -> None:
                job.run()
                out = VAR / "sim"
                out.mkdir(parents=True, exist_ok=True)
                (out / f"{job.id}.json").write_text(dumps(job.state()), encoding="utf-8")

            threading.Thread(target=run, daemon=True).start()
            return job.state()

    def start_live(self, body: dict[str, Any]) -> dict[str, Any]:
        with self.lock:
            if self.live is not None and self.live.status not in ("done", "error", "stopped"):
                raise ValueError("un meci real rulează deja")
            roster = body.get("roster") or []
            self._check(roster)
            teams = sum(max(1, int(e.get("count", 1))) for e in roster)
            if teams > 30:
                raise ValueError("cel mult 30 de echipe într-un meci real (limita de creare pe lot a serverului)")
            match = LiveMatch(self.new_id(), roster, body.get("params") or {}, int(body.get("rounds", 1)), self.server)
            self.live = match
            threading.Thread(target=match.run, daemon=True).start()
            return match.state()

    def start_campaign(self, body: dict[str, Any]) -> dict[str, Any]:
        with self.lock:
            if self.campaign is not None and self.campaign.status not in ("done", "error", "stopped"):
                raise ValueError("o campanie rulează deja")
            setups = body.get("setups") or []
            if not setups:
                raise ValueError("alege cel puțin un setup")
            for st in setups:
                self._check(st.get("roster") or [])
                teams = sum(max(1, int(e.get("count", 1))) for e in st["roster"])
                if teams > 30:
                    raise ValueError(f"setup-ul {st.get('name')!r} are {teams} echipe; maximum 30")
            parallel = max(1, min(8, int(body.get("parallel", 5))))
            camp = Campaign(self.new_id(), setups, body.get("params") or {}, int(body.get("rounds", 3)),
                            parallel, int(body.get("repeats", 1)), int(body.get("heap_mb", 384)))
            self.campaign = camp
            threading.Thread(target=camp.run, daemon=True).start()
            return camp.state()

    def history(self) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        for path in sorted((VAR / "sim").glob("*.json"), reverse=True)[:60]:
            items.append({"mode": "sim", "id": path.stem, "file": f"sim/{path.name}", "mtime": path.stat().st_mtime})
        for path in sorted((VAR / "live").glob("*/report.json"), reverse=True)[:60]:
            items.append({"mode": "live", "id": path.parent.name, "file": f"live/{path.parent.name}/report.json",
                          "mtime": path.stat().st_mtime})
        for path in sorted((VAR / "campaign").glob("*.json"), reverse=True)[:60]:
            items.append({"mode": "campaign", "id": path.stem, "file": f"campaign/{path.name}", "mtime": path.stat().st_mtime})
        items.sort(key=lambda i: -i["mtime"])
        return items


ARENA = Arena()


def lab_campaigns() -> list[dict[str, Any]]:
    """Verified campaigns (arena/lab.py) that have a summary, newest first."""
    items: list[dict[str, Any]] = []
    for path in (VAR / "lab").glob("*/summary.json"):
        try:
            summary = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        health = summary.get("health") or {}
        items.append({"id": path.parent.name, "mtime": path.stat().st_mtime, "focus": summary.get("focus"),
                      "games_ok": health.get("games_ok", 0), "games_excluded": health.get("games_excluded", 0)})
    items.sort(key=lambda i: -i["mtime"])
    return items


class _Server(ThreadingHTTPServer):
    # On Windows SO_REUSEADDR lets a second server bind a port that is already in use, and requests
    # then go to either of them. Refuse instead, and try the next port.
    allow_reuse_address = os.name != "nt"
    daemon_threads = True


class Handler(BaseHTTPRequestHandler):
    server_version = "SpiceArena/1.0"

    def log_message(self, fmt: str, *args: Any) -> None:  # quiet console
        return

    # ------------------------------------------------------------------ plumbing

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, data: Any, code: int = 200) -> None:
        self._send(code, dumps(data).encode("utf-8"), "application/json; charset=utf-8")

    def _body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(length) or b"{}") if length else {}

    def _fail(self, exc: Exception, code: int = 400) -> None:
        self._json({"error": f"{exc}"}, code)

    # ------------------------------------------------------------------ routes

    def do_GET(self) -> None:
        url = urlparse(self.path)
        path = url.path
        try:
            if path in ("/", "/index.html"):
                self._send(200, (STATIC / "arena.html").read_bytes(), "text/html; charset=utf-8")
            elif path in ("/ghid", "/ghid.html"):
                self._send(200, (STATIC / "ghid.html").read_bytes(), "text/html; charset=utf-8")
            elif path in ("/radiografie", "/lab"):
                self._send(200, (STATIC / "lab.html").read_bytes(), "text/html; charset=utf-8")
            elif path == "/api/lab":
                self._json(lab_campaigns())
            elif path == "/api/lab/summary":
                name = parse_qs(url.query).get("id", [""])[0]
                target = VAR / "lab" / name / "summary.json"
                if not re.fullmatch(r"[A-Za-z0-9_.-]+", name) or name.startswith(".") or not target.exists():
                    raise FileNotFoundError(name)
                self._send(200, target.read_bytes(), "application/json; charset=utf-8")
            elif path == "/api/catalog":
                self._json(ARENA.catalog())
            elif path == "/api/server":
                self._json(ARENA.server.state())
            elif path == "/api/sim":
                self._json(ARENA.sim.state() if ARENA.sim else None)
            elif path == "/api/live":
                self._json(ARENA.live.state() if ARENA.live else None)
            elif path == "/api/campaign":
                self._json(ARENA.campaign.state() if ARENA.campaign else None)
            elif path == "/api/history":
                self._json(ARENA.history())
            elif path == "/api/report":
                rel = parse_qs(url.query).get("file", [""])[0]
                target = (VAR / rel).resolve()
                if VAR.resolve() not in target.parents or target.suffix != ".json" or not target.exists():
                    raise FileNotFoundError(rel)
                self._send(200, target.read_bytes(), "application/json; charset=utf-8")
            else:
                self._json({"error": "not found"}, 404)
        except FileNotFoundError as exc:
            self._fail(exc, 404)
        except Exception as exc:
            traceback.print_exc()
            self._fail(exc, 500)

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        try:
            body = self._body()
            if path == "/api/server/start":
                threading.Thread(target=self._start_server, daemon=True).start()
                self._json(ARENA.server.state())
            elif path == "/api/server/stop":
                ARENA.server.stop()
                self._json(ARENA.server.state())
            elif path == "/api/sim/start":
                self._json(ARENA.start_sim(body))
            elif path == "/api/sim/stop":
                if ARENA.sim:
                    ARENA.sim.cancel()
                self._json({"ok": True})
            elif path == "/api/live/start":
                self._json(ARENA.start_live(body))
            elif path == "/api/campaign/start":
                self._json(ARENA.start_campaign(body))
            elif path == "/api/campaign/stop":
                if ARENA.campaign:
                    ARENA.campaign.stop()
                self._json({"ok": True})
            elif path == "/api/live/stop":
                if ARENA.live:
                    ARENA.live.stop()
                self._json({"ok": True})
            else:
                self._json({"error": "not found"}, HTTPStatus.NOT_FOUND)
        except (ValueError, KeyError) as exc:
            self._fail(exc, 400)
        except Exception as exc:
            traceback.print_exc()
            self._fail(exc, 500)

    @staticmethod
    def _start_server() -> None:
        try:
            ARENA.server.start()
        except Exception as exc:  # the state endpoint reports it
            ARENA.server.error = str(exc)


def main() -> int:
    ap = argparse.ArgumentParser(description="SpiceRush arena")
    ap.add_argument("--port", type=int, default=8777)
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()
    httpd = None
    for port in range(args.port, args.port + 20):
        try:
            httpd = _Server(("127.0.0.1", port), Handler)
            break
        except OSError:
            continue
    if httpd is None:
        print(f"niciun port liber între {args.port} și {args.port + 19}")
        return 1
    url = f"http://127.0.0.1:{httpd.server_address[1]}"
    print(f"Arena: {url}   (Ctrl+C oprește arena și serverul de joc pornit de ea)", flush=True)
    if not args.no_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if ARENA.live is not None:
            ARENA.live.stop()
        if ARENA.campaign is not None:
            ARENA.campaign.stop()
            for srv in ARENA.campaign.servers:
                srv.stop()
        ARENA.server.stop()
        httpd.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
