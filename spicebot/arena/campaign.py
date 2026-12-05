"""Campaign: several 1:1 matches at the same time, each on its own instance of the official server.

One server runs one game at a time, so a campaign starts ``parallel`` servers on their own ports
(each with its own in-memory database: separate worlds that cannot see each other) and feeds them a
queue of matches: every setup (a line-up of challengers around the same SpiceBot entries), repeated
``repeats`` times. Each match is an ordinary live match (arena/live.py): separate bot processes,
real HTTP and SSE, a series of rounds ranked by the server itself.

The summary answers one question: how does SpiceBot do against each setup, and overall?
"""

from __future__ import annotations

import queue
import statistics
import threading
import time
import traceback
from collections import Counter, defaultdict
from typing import Any

import httpx

from arena.core import VAR, base_settings, dumps, merged_params, validate_spec
from arena.live import GameServer, LiveMatch

BASE_PORT = 8091


def _port_free(port: int) -> bool:
    try:
        httpx.get(f"http://127.0.0.1:{port}/health", timeout=0.5)
        return False  # something answers there
    except httpx.HTTPError:
        return True


class Campaign:
    def __init__(self, campaign_id: str, setups: list[dict[str, Any]], params: dict[str, Any], rounds: int,
                 parallel: int, repeats: int, heap_mb: int = 384) -> None:
        self.id = campaign_id
        self.setups = setups            # [{"name": ..., "roster": [...]}, ...]
        self.params = merged_params(params)
        self.rounds = max(1, int(rounds))
        self.parallel = max(1, int(parallel))
        self.repeats = max(1, int(repeats))
        self.heap_mb = heap_mb
        self.status = "starting"
        self.error: str | None = None
        self.servers: list[GameServer] = []
        self.matches: list[dict[str, Any]] = []   # one per (setup, repeat), in queue order
        self.live: dict[str, LiveMatch] = {}
        self.started = time.time()
        self.finished: float | None = None
        self.log: list[str] = []
        self._stop = False
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ control

    def say(self, text: str) -> None:
        with self._lock:
            self.log.append(f"{time.strftime('%H:%M:%S')}  {text}")
            self.log = self.log[-200:]

    def stop(self) -> None:
        self._stop = True
        for m in list(self.live.values()):
            m.stop()

    def run(self) -> None:
        try:
            strategy = dict(base_settings().strategy)
            for setup in self.setups:
                if not setup.get("roster"):
                    raise ValueError(f"setup-ul {setup.get('name')!r} nu are echipe")
                for entry in setup["roster"]:
                    validate_spec(entry, strategy)
            jobs: queue.Queue[dict[str, Any]] = queue.Queue()
            for rep in range(self.repeats):
                for i, setup in enumerate(self.setups):
                    item = {"key": f"s{i + 1}r{rep + 1}", "setup": i, "name": setup["name"], "repeat": rep + 1,
                            "status": "în așteptare", "match_id": None, "port": None, "result": None}
                    self.matches.append(item)
                    jobs.put(item)

            self.status = "servers"
            workers = min(self.parallel, len(self.matches))
            ports: list[int] = []
            port = BASE_PORT
            while len(ports) < workers and port < BASE_PORT + 200:
                if _port_free(port):
                    ports.append(port)
                port += 1
            self.servers = [GameServer(p, heap_mb=self.heap_mb) for p in ports]
            self.say(f"pornesc {len(self.servers)} servere oficiale (porturile {ports[0]}–{ports[-1]})")
            errors: list[str] = []

            def boot(srv: GameServer) -> None:
                try:
                    srv.start(wait_s=240)
                except Exception as exc:
                    errors.append(f"{srv.port}: {exc}")

            boots = [threading.Thread(target=boot, args=(s,)) for s in self.servers]
            for t in boots:
                t.start()
            for t in boots:
                t.join()
            alive = [s for s in self.servers if s.healthy()]
            for e in errors:
                self.say(f"server eșuat: {e}")
            if not alive:
                raise RuntimeError("niciun server nu a pornit; vezi var/arena/server/")
            self.say(f"{len(alive)} servere gata; {len(self.matches)} meciuri în coadă")
            self.status = "running"

            def worker(srv: GameServer) -> None:
                while not self._stop:
                    try:
                        item = jobs.get_nowait()
                    except queue.Empty:
                        return
                    setup = self.setups[item["setup"]]
                    match_id = f"{self.id}-{item['key']}"
                    match = LiveMatch(match_id, setup["roster"], self.params, self.rounds, srv)
                    item.update(status="rulează", match_id=match_id, port=srv.port)
                    self.live[item["key"]] = match
                    self.say(f"{item['name']} #{item['repeat']} pornește pe portul {srv.port}")
                    match.run()
                    item["status"] = match.status
                    item["result"] = self._match_result(match, setup["roster"])
                    r = item["result"]
                    self.say(f"{item['name']} #{item['repeat']}: {match.status}; câștigă {r.get('winner', '?')}"
                             + (f", SpiceBot locul {r['spice'][0]['rank']}/{r['teams']}" if r.get("spice") else ""))
                    self._save()

            threads = [threading.Thread(target=worker, args=(s,), daemon=True) for s in alive]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            self.status = "stopped" if self._stop else "done"
        except Exception as exc:
            self.status = "error"
            self.error = f"{type(exc).__name__}: {exc}"
            self.say(f"EROARE: {exc}")
            traceback.print_exc()
        finally:
            for s in self.servers:
                s.stop()
            self.finished = time.time()
            self._save()

    # ------------------------------------------------------------------ results

    @staticmethod
    def _match_result(match: LiveMatch, roster: list[dict[str, Any]]) -> dict[str, Any]:
        kinds = {(e.get("label") or e.get("name")): e.get("kind") for e in roster}
        seats = {s["name"]: s for s in match.seats if "name" in s}
        combined = (match.combined or {}).get("standings") or []
        table = []
        for row in combined:
            seat = seats.get(row["teamName"])
            if seat is None:
                continue
            table.append({
                "team": seat["team"], "entry": seat["entry"], "kind": kinds.get(seat["entry"]),
                "total": row["overallScore"], "classification": row.get("classificationStatus"),
                "rounds": [x.get("score") for x in row.get("roundScores", [])],
            })
        for pos, row in enumerate(table, 1):
            row["rank"] = pos
        deadlines = defaultdict(int)
        rejected = defaultdict(int)
        for rr in match.round_results:
            for name, sm in (rr.get("summaries") or {}).items():
                team = seats.get(name, {}).get("team", name)
                deadlines[team] += sm.get("deadlines_missed") or 0
                rejected[team] += sm.get("actions_rejected") or 0
        spice = [r for r in table if r["kind"] == "spicebot"]
        rivals = [r for r in table if r["kind"] != "spicebot"]
        best_rival = max((r["total"] for r in rivals), default=0)
        for r in spice:
            r["vs_best_rival"] = (r["total"] / best_rival) if best_rival else None
            r["beaten_by"] = [x["entry"] for x in table if x["rank"] < r["rank"] and x["kind"] != "spicebot"]
            r["deadlines_missed"] = deadlines[r["team"]]
            r["actions_rejected"] = rejected[r["team"]]
        return {
            "teams": len(table), "table": table, "spice": spice,
            "winner": table[0]["team"] if table else None,
            "error": match.error, "map": match.map,
        }

    def summary(self) -> dict[str, Any]:
        done = [m for m in self.matches if m.get("result") and m["result"].get("table")]
        per_entry: dict[str, list[dict[str, Any]]] = defaultdict(list)
        per_setup: dict[str, list[dict[str, Any]]] = defaultdict(list)
        beaten_by: Counter[str] = Counter()
        for m in done:
            for r in m["result"]["spice"]:
                row = {**r, "teams": m["result"]["teams"], "setup": m["name"]}
                per_entry[r["entry"]].append(row)
                per_setup[m["name"]].append(row)
                beaten_by.update(r["beaten_by"])

        def stats(rows: list[dict[str, Any]]) -> dict[str, Any]:
            n = len(rows)
            ratios = [r["vs_best_rival"] for r in rows if r["vs_best_rival"] is not None]
            return {
                "matches": n,
                "win": sum(r["rank"] == 1 for r in rows) / n,
                "top3": sum(r["rank"] <= 3 for r in rows) / n,
                "rank": statistics.fmean(r["rank"] for r in rows),
                "percentile": statistics.fmean(1 - (r["rank"] - 1) / max(1, r["teams"] - 1) for r in rows),
                "vs_best_rival": statistics.fmean(ratios) if ratios else None,
                "dnq": sum(1 for r in rows if r["classification"]) / n,
                "deadlines_missed": sum(r["deadlines_missed"] for r in rows),
                "actions_rejected": sum(r["actions_rejected"] for r in rows),
            }

        return {
            "matches_done": len(done),
            "matches_total": len(self.matches),
            "entries": [{"entry": e, **stats(rows)} for e, rows in per_entry.items()],
            "setups": [{"setup": s, **stats(rows)} for s, rows in per_setup.items()],
            "beaten_by": beaten_by.most_common(12),
        }

    def state(self) -> dict[str, Any]:
        matches = []
        for m in self.matches:
            live = self.live.get(m["key"])
            item = {k: m[k] for k in ("key", "name", "repeat", "status", "match_id", "port", "result")}
            if live is not None and live.status not in ("done", "error", "stopped"):
                item["status"] = live.status
                item["live"] = {
                    "round": live.round, "rounds": live.rounds, "phase": live.phase, "tick": live.tick,
                    "top": live.standings[:4], "elapsed_s": round(time.time() - live.started),
                }
            matches.append(item)
        return {
            "id": self.id, "mode": "campaign", "status": self.status, "error": self.error,
            "params": self.params, "rounds": self.rounds, "parallel": self.parallel, "repeats": self.repeats,
            "setups": self.setups, "servers": [s.state(probe=False) for s in self.servers], "matches": matches,
            "summary": self.summary(), "log": self.log[-60:],
            "elapsed_s": round((self.finished or time.time()) - self.started, 1),
        }

    def _save(self) -> None:
        try:
            out = VAR / "campaign"
            out.mkdir(parents=True, exist_ok=True)
            (out / f"{self.id}.json").write_text(dumps(self.state()), encoding="utf-8")
        except OSError:
            pass
