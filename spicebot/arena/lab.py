"""Lab: campaigns of real 1:1 matches run in parallel, every game X-rayed and verified.

    .venv/bin/python -m arena.lab run --plan arena/plans/competition.json --parallel 6
    .venv/bin/python -m arena.lab report var/arena/lab/<campaign>

A campaign plays every scenario of a plan (a line-up, game settings, a number of repeats) as live
matches on the organizers' own server, several at a time, each on its own server instance. It
reuses the arena's live match unchanged (arena/live.py: one process per bot, the real runtime)
and adds what a campaign needs before its numbers can be trusted:

  * each game is rebuilt from the server's log and replayed through our rules engine
    (arena/xray.py); a game counts only if the replay agrees with the server exactly;
  * each game gets a health record (bots connected before the auction, a summary from every bot,
    missed deadlines, how regular the server's ticks were); a game that fails it is listed and
    kept out of the averages instead of being counted as zeros;
  * servers are started with a Java that can run the jar, with the default JIT and collector, and
    one at a time; matches start staggered, so a laptop is not asked to boot everything at once;
  * every result file is written by exactly one thread, through a rename.

Nothing here changes the bot: SpiceBot runs exactly as the arena starts it.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import queue
import re
import shutil
import statistics
import subprocess
import sys
import threading
import time
import traceback
import zipfile
from itertools import pairwise
from pathlib import Path
from typing import Any

import httpx

from arena import xray
from arena.core import VAR, base_settings, dumps, game_params, merged_params, validate_spec
from arena.live import JAR, LiveMatch
from spicebot.tools.local_organizer import ADMIN_SECRET

LAB = VAR / "lab"
BASE_PORT = 8201  # away from the arena's own 8080 and 8091+
IS_WINDOWS = os.name == "nt"

# --------------------------------------------------------------------------- the server


def _java_major(binary: str) -> int | None:
    try:
        out = subprocess.run([binary, "-version"], capture_output=True, text=True, timeout=20, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.search(r'version "(\d+)', out.stderr + out.stdout)
    return int(m.group(1)) if m else None


def _jar_java_version() -> int:
    """The Java release the server jar was built for (its manifest says so)."""
    try:
        with zipfile.ZipFile(JAR) as z:
            manifest = z.read("META-INF/MANIFEST.MF").decode("utf-8", "replace")
    except (OSError, KeyError, zipfile.BadZipFile):
        return 0
    m = re.search(r"^Java-Version: (\d+)", manifest, re.M)
    return int(m.group(1)) if m else 0


def find_java() -> str:
    """A ``java`` able to run the server jar. The first on PATH is not always one: a machine can
    have an older JDK there and the build's JDK elsewhere."""
    need = _jar_java_version()
    candidates: list[str] = []
    if os.environ.get("ARENA_JAVA"):
        candidates.append(os.environ["ARENA_JAVA"])
    if os.environ.get("JAVA_HOME"):
        candidates.append(str(Path(os.environ["JAVA_HOME"]) / "bin" / "java"))
    on_path = shutil.which("java")
    if on_path:
        candidates.append(on_path)
    candidates += ["/opt/homebrew/opt/openjdk/bin/java", "/usr/local/opt/openjdk/bin/java"]
    seen = []
    for c in candidates:
        if c in seen:
            continue
        seen.append(c)
        major = _java_major(c)
        if major is not None and major >= need:
            return c
    raise RuntimeError(
        f"niciun Java >= {need} găsit (încercat: {', '.join(seen) or 'nimic'}); "
        "setează ARENA_JAVA la calea unui java potrivit"
    )


class LabServer:
    """One instance of the organizers' server for a campaign worker. Same interface as
    arena.live.GameServer (``url``, ``start``, ``healthy``, ``stop``), plus price changes in the log."""

    def __init__(self, port: int, log_path: Path, java: str, heap_mb: int = 512) -> None:
        self.port = port
        self.url = f"http://127.0.0.1:{port}"
        self.log_path = log_path
        self.java = java
        self.heap_mb = heap_mb
        self.proc: subprocess.Popen[Any] | None = None
        self.error: str | None = None

    def healthy(self) -> bool:
        try:
            return httpx.get(f"{self.url}/health", timeout=1.0).status_code == 200
        except httpx.HTTPError:
            return False

    def start(self, wait_s: float = 180.0) -> None:
        if self.proc is not None and self.proc.poll() is None and self.healthy():
            return
        if self.healthy():
            raise RuntimeError(f"portul {self.port} are deja un server care nu e al acestei campanii")
        if not JAR.exists():
            raise RuntimeError(f"lipsește {JAR.name}: cd game-server && mvn -q -DskipTests package")
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        log = self.log_path.open("a", encoding="utf-8")
        flags = subprocess.CREATE_NEW_PROCESS_GROUP if IS_WINDOWS else 0  # type: ignore[attr-defined]
        self.proc = subprocess.Popen(
            [self.java, f"-Xmx{self.heap_mb}m", "-jar", str(JAR), "--spring.profiles.active=local",
             f"--server.port={self.port}", f"--management.server.port={self.port}",
             f"--logging.file.name={self.log_path.with_suffix('.file.log')}", xray.PRICE_LOG_FLAG],
            cwd=self.log_path.parent, stdout=log, stderr=subprocess.STDOUT, creationflags=flags,
        )
        deadline = time.time() + wait_s
        while time.time() < deadline:
            if self.proc.poll() is not None:
                self.error = f"serverul de pe portul {self.port} s-a oprit la pornire; vezi {self.log_path}"
                raise RuntimeError(self.error)
            if self.healthy():
                return
            time.sleep(0.4)
        self.error = f"serverul de pe portul {self.port} nu a răspuns în {wait_s:.0f} s"
        raise RuntimeError(self.error)

    def stop(self) -> None:
        proc, self.proc = self.proc, None
        if proc is None or proc.poll() is not None:
            return
        if IS_WINDOWS:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, check=False)
        else:
            proc.terminate()
        try:
            proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            proc.kill()


def _free_ports(count: int, first: int = BASE_PORT) -> list[int]:
    import socket

    ports: list[int] = []
    port = first
    while len(ports) < count and port < first + 400:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
            except OSError:
                port += 1
                continue
        ports.append(port)
        port += 1
    if len(ports) < count:
        raise RuntimeError("nu sunt destule porturi libere pentru serverele campaniei")
    return ports


def capture_world(http: httpx.Client) -> dict[str, Any]:
    """The running game's map as the server holds it (ids included), read with the admin secret."""
    state = http.get("/game/state")
    state.raise_for_status()
    st = state.json()
    sup = http.get("/suppliers")
    sup.raise_for_status()
    stores = []
    for s in st["stores"]:
        d = http.get(f"/stores/{s['id']}")
        d.raise_for_status()
        stores.append({"id": s["id"], "name": s["name"], "capacity": d.json()["shelfCapacity"]})
    return {
        "game": st.get("gameName"),
        "map_id": st.get("mapId"),
        "auction": st.get("auctionSettings"),
        "stores": stores,
        "zones": [{"id": z["id"], "name": z["name"], "population": z["population"], "storeIds": z["storeIds"]} for z in st["zones"]],
        "suppliers": [{"id": s["id"], "name": s["name"], "price": s["pricePerUnit"], "capacity": s["capacityPerTick"]} for s in sup.json()],
    }


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".tmp{threading.get_ident()}")
    tmp.write_text(dumps(data), encoding="utf-8")
    os.replace(tmp, path)


# --------------------------------------------------------------------------- one match


def _quantile(values: list[float], q: float) -> float:
    s = sorted(values)
    if not s:
        return 0.0
    k = (len(s) - 1) * q
    lo, hi = int(k), min(len(s) - 1, int(k) + 1)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def build_xray(log_path: Path, game_id: int, snapshot: dict[str, Any], p: dict[str, Any],
               seats: list[dict[str, Any]], standings: list[dict[str, Any]],
               counters: dict[str, dict[str, Any]] | None = None) -> tuple[dict[str, Any], xray.Replay]:
    """The X-ray of one game: replay it from the server's log and measure every team.

    ``seats`` are rows ``{"name": server team name, "team": display name, "entry": label, "kind": ...}``."""
    events, team_names = xray.read_game_log(log_path, game_id)
    rep = xray.replay_game(
        events, team_names, snapshot, game_params(p), game_id=game_id, playing_ticks=int(p["playingTicks"]),
        starting_balance=int(p["startingBalance"]), teams=[s["name"] for s in seats], standings=standings or None,
    )
    rank_of = {row["team"]: row["rank"] for row in standings}
    class_of = {row["team"]: row.get("classification") for row in standings}
    slots = int(p["auctionMaxStoresPerTeam"])
    teams = []
    for s in seats:
        m = xray.team_metrics(rep, s["name"])
        m.update(entry=s["entry"], display=s["team"], kind=s["kind"], rank=rank_of.get(s["name"]),
                 classification=class_of.get(s["name"]), counters=(counters or {}).get(s["name"]),
                 hindsight=xray.replay_hindsight(rep, s["name"], max_stores=slots))
        m["hindsight_capture"] = m["hindsight"]["capture"]
        m["hindsight_customers"] = m["hindsight"]["best"]["customers"]
        m["hindsight_cost"] = m["hindsight"]["best"]["cost"]
        teams.append(m)
    teams.sort(key=lambda m: (m["rank"] is None, m["rank"] or 0))
    gaps = [b - a for a, b in pairwise(rep.tick_ms)]
    out = {
        "verified": rep.verified, "verdict": rep.verdict, "mismatches": rep.mismatches[:10],
        "ticks": rep.ticks, "cheapest": rep.cheapest, "wholesale_mean": rep.wholesale_mean,
        "population": sum(rep.zone_population.values()),
        "stores_total": len(rep.store_names), "stores_owned": len(rep.stores),
        "teams": teams, "auction": xray.auction_table(rep), "zones": xray.zone_table(rep),
        "series": {s["team"]: xray.store_series(rep, s["name"]) for s in seats if s["kind"] == "spicebot"},
        "tick_gap_ms": {
            "median": statistics.median(gaps) if gaps else None,
            "p95": _quantile([float(g) for g in gaps], 0.95) if gaps else None,
            "max": max(gaps) if gaps else None,
            "late": sum(1 for g in gaps if g > LATE_FACTOR * int(p["tickIntervalMs"])),
            "ticks": len(gaps),
        },
    }
    return out, rep


def rebuild_snapshot(record: dict[str, Any], rnd: dict[str, Any], supplier_offset: int) -> dict[str, Any]:
    """The map of a game whose snapshot was not saved (campaigns run before snapshots were kept).

    The arena generates a match's map from the match id, so it can be generated again; store ids
    come from the auction table saved with the match. Supplier ids depend on how many maps the
    server had been given before, which is not recorded: the caller tries offsets and keeps the
    one whose replay agrees with the server."""
    from arena.core import default_map, make_map

    p = record["params"]
    if p.get("map", "default") == "default":
        gm = default_map()
        return {
            "stores": [{"id": s.id, "name": s.name, "capacity": s.capacity} for s in gm.stores],
            "zones": [{"id": z.id, "name": z.name, "population": z.population, "storeIds": list(z.store_ids)} for z in gm.zones],
            "suppliers": [{"id": s.id, "name": s.name, "price": s.price, "capacity": s.capacity} for s in gm.suppliers],
        }
    gm = make_map(p, int(record["teams"]), f"{record['match_id']}/map")
    rows = (rnd.get("xray") or {}).get("auction", [])
    by_base = {row["store"].rsplit(" ", 1)[0]: row["store_id"] for row in rows}
    server_name = {row["store_id"]: row["store"] for row in rows}
    local = {s.id: by_base[s.name.replace(" ", "")] for s in gm.stores}
    return {
        "stores": [{"id": local[s.id], "name": server_name[local[s.id]], "capacity": s.capacity} for s in gm.stores],
        "zones": [{"id": i + 1, "name": z.name, "population": z.population, "storeIds": [local[x] for x in z.store_ids]}
                  for i, z in enumerate(gm.zones)],
        "suppliers": [{"id": supplier_offset + i + 1, "name": s.name, "price": s.price, "capacity": s.capacity}
                      for i, s in enumerate(gm.suppliers)],
    }


def rexray(out_dir: Path, say: Any = print) -> None:
    """Recompute every X-ray of a campaign from what it kept on disk (server logs, match records),
    so a campaign already played can be read with analyses added later."""
    for path in sorted((out_dir / "matches").glob("*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        log_path = out_dir / "server" / f"server-{record.get('port')}.log"
        p = record.get("params") or {}
        for rnd in record.get("rounds", []):
            old = rnd.get("xray") or {}
            seats = record.get("seats") or [
                {"name": t["team"], "team": t["display"], "entry": t["entry"], "kind": t["kind"]} for t in old.get("teams", [])
            ]
            counters = {t["team"]: t.get("counters") for t in old.get("teams", []) if t.get("counters")}
            if not seats or not log_path.exists():
                continue
            candidates: list[dict[str, Any]] = []
            if rnd.get("snapshot"):
                candidates.append(rnd["snapshot"])
            elif p.get("map", "default") == "default":
                candidates.append(rebuild_snapshot(record, rnd, 0))
            else:
                # Default map: 7 suppliers; every generated map uploaded before this one added its own.
                count = max(1, int(p.get("supplierCount", 7)))
                candidates += [rebuild_snapshot(record, rnd, 7 + k * count) for k in range(0, 40)]
            best = None
            for snap in candidates:
                try:
                    x, _ = build_xray(log_path, rnd["game_id"], snap, p, seats, rnd.get("standings") or [], counters)
                except Exception:
                    continue
                best = (x, snap)
                if x["verified"]:
                    break
            if best is None or not best[0]["verified"]:
                say(f"{record['match_id']} runda {rnd['round']}: radiografia nu a putut fi refăcută exact; rămâne cea veche")
                continue
            rnd["xray"], rnd["snapshot"] = best
            health = rnd["health"]
            all_counters = {s["name"]: counters.get(s["name"]) for s in seats}
            if "missing_reports" not in health:  # records written before problems and warnings were told apart
                health["missing_reports"] = [n for n, c in all_counters.items() if not c]
                health["fatal"] = [w for w in health.get("problems", []) if w.startswith(("serverul nu", "harta jocului"))]
            judge(health, {s["name"]: s["kind"] for s in seats}, {s["name"]: s["team"] for s in seats}, all_counters, rnd["xray"])
        record["ok"] = record.get("status") == "done" and bool(record.get("rounds")) and all(r["health"].get("ok") for r in record["rounds"])
        record.setdefault("seats", [
            {"name": t["team"], "team": t["display"], "entry": t["entry"], "kind": t["kind"]}
            for t in ((record.get("rounds") or [{}])[0].get("xray") or {}).get("teams", [])
        ])
        _write_json(path, record)


#: A tick is late beyond this multiple of the game's tick interval. A few late ticks do not change
#: a game (bots just get longer to answer); many mean the machine was deciding outcomes.
LATE_FACTOR = 1.5
LATE_SHARE_LIMIT = 0.02
#: Kinds of roster entries whose own trouble invalidates a game for analysis.
FOCUS_KINDS = ("spicebot", "prototype", "baseline")

_SPAWN_GATE = threading.Lock()


class LabLiveMatch(LiveMatch):
    """The arena's live match, with bot processes started one after another and at a lower
    priority than the game servers.

    Starting twenty interpreters in the same instant takes several CPU-seconds. Measured in
    campaign `concurs-a` (six matches at a time): each time a match started, the ticks of the
    games already running on the other servers came 250-650 ms late, and requests that fell in
    that moment timed out. Spreading the starts and keeping the servers ahead of the bots in the
    scheduler removes the burst; inside one match every bot is still treated alike."""

    spawn_gap_s = 0.12
    niceness = 5

    def _spawn(self, seat: dict[str, Any], round_no: int) -> subprocess.Popen[Any]:
        with _SPAWN_GATE:  # across matches too: two matches never start their bots together
            proc = super()._spawn(seat, round_no)
            if not IS_WINDOWS and self.niceness:
                with contextlib.suppress(OSError, AttributeError):
                    os.setpriority(os.PRIO_PROCESS, proc.pid, self.niceness)
            time.sleep(self.spawn_gap_s)
        return proc


def judge(health: dict[str, Any], kinds: dict[str, str], display: dict[str, str],
          counters: dict[str, dict[str, Any] | None], xray_out: dict[str, Any] | None) -> None:
    """Sort what went wrong in a game into ``problems`` (the game is left out of the averages)
    and ``warnings`` (it is kept, and the report says so). Fills ``health`` in place."""
    problems: list[str] = list(health.get("fatal") or [])
    warnings: list[str] = []
    lobby = health.get("lobby_ready")
    if lobby:
        ready, total = lobby.split("/")
        if ready != total:
            problems.append(f"doar {lobby} boți conectați la pornirea licitației")
    for name in health.get("missing_reports") or []:
        problems.append(f"fără raport de la {display.get(name, name)} (procesul nu s-a încheiat singur)")
    for name, c in counters.items():
        for key in ("deadlines_missed", "agent_errors", "strategy_fallbacks", "uncertain_writes"):
            if c and c.get(key):
                line = f"{display.get(name, name)}: {key}={c[key]}"
                (problems if kinds.get(name) in FOCUS_KINDS else warnings).append(line)
    if health.get("focus_late_bids"):
        problems.append(f"{health['focus_late_bids']} oferte ale botului nostru au ajuns după termen")
    if xray_out is None:
        problems.append("fără radiografie")
    else:
        if not xray_out["verified"]:
            problems.append(f"radiografia nu se potrivește cu serverul: {xray_out['verdict']}")
        gaps = xray_out.get("tick_gap_ms") or {}
        late, ticks = gaps.get("late") or 0, gaps.get("ticks") or 0
        health["tick_gap_ms"] = gaps
        health["late_ticks"] = late
        if ticks and late / ticks > LATE_SHARE_LIMIT:
            problems.append(f"{late} din {ticks} tick-uri au întârziat (cel mai lung: {gaps.get('max')} ms)")
        elif late:
            warnings.append(f"{late} din {ticks} tick-uri au întârziat (cel mai lung: {gaps.get('max')} ms)")
    health["deadlines_missed"] = sum(((c or {}).get("deadlines_missed") or 0) for c in counters.values())
    health["bids_refused"] = sum(((c or {}).get("bids_refused") or 0) for c in counters.values())
    health["actions_rejected"] = sum(((c or {}).get("actions_rejected") or 0) for c in counters.values())
    health["problems"], health["warnings"], health["ok"] = problems, warnings, not problems


def _late_bids(bot_dir: Path) -> int:
    """Decisive bids of a bot that the server refused as too late, from the bot's own journal."""
    late = 0
    for path in bot_dir.glob("journal/*.jsonl"):
        try:
            for line in path.read_text(encoding="utf-8").splitlines():
                if '"bid"' not in line:
                    continue
                rec = json.loads(line)
                if rec.get("kind") != "bid":
                    continue
                too_late = rec.get("accepted") is False and rec.get("code") in ("ROUND_EXPIRED", "NO_OPEN_ROUND", "ROUND_CLOSED", "DEADLINE")
                if too_late or rec.get("accepted") is None:  # refused as late, or no answer at all
                    late += 1
        except (OSError, ValueError):
            continue
    return late


def run_match(job: dict[str, Any], server: LabServer, out_dir: Path) -> dict[str, Any]:
    """Play one job (a series of rounds) and return its record: results, health, X-ray."""
    match = LabLiveMatch(job["match_id"], job["roster"], job["params"], job["rounds"], server)
    snapshots: dict[int, dict[str, Any]] = {}
    capture_errors: list[str] = []
    stop = threading.Event()

    def observe() -> None:
        with httpx.Client(base_url=server.url, headers={"X-Admin-Secret": ADMIN_SECRET}, timeout=8.0) as http:
            while not stop.is_set():
                gid = match.game_id
                if gid and gid not in snapshots and match.status in ("auction", "playing"):
                    try:
                        snapshots[gid] = capture_world(http)
                    except Exception as exc:  # retried on the next pass
                        if len(capture_errors) < 5:
                            capture_errors.append(f"{type(exc).__name__}: {exc}")
                stop.wait(0.3)

    watcher = threading.Thread(target=observe, daemon=True)
    watcher.start()
    started = time.time()
    try:
        match.run()
    finally:
        stop.set()
        watcher.join(timeout=10)

    p = match.params
    seats = [s for s in match.seats if "name" in s]
    kind_of = {s["name"]: s["spec"].get("kind") for s in seats}
    display_of = {s["name"]: s["team"] for s in seats}
    lobby = [m.group(1, 2) for line in match.log if (m := re.search(r"conectați în lobby: (\d+)/(\d+)", line))]
    record: dict[str, Any] = {
        "match_id": job["match_id"], "scenario": job["scenario"], "repeat": job["repeat"], "port": server.port,
        "status": match.status, "error": match.error, "elapsed_s": round(time.time() - started, 1),
        "params": p, "map": match.map, "teams": len(seats), "rounds": [], "log": match.log[-40:],
        "capture_errors": capture_errors,
        "seats": [{"name": s["name"], "team": s["team"], "entry": s["entry"], "kind": kind_of[s["name"]]} for s in seats],
    }
    for idx, rr in enumerate(match.round_results):
        gid = rr["game_id"]
        health: dict[str, Any] = {"lobby_ready": None, "fatal": [], "missing_reports": [], "focus_late_bids": 0}
        if idx < len(lobby):
            health["lobby_ready"] = f"{lobby[idx][0]}/{lobby[idx][1]}"
        counters: dict[str, dict[str, Any] | None] = {}
        for s in seats:
            bot_dir = match.dir / f"round{rr['round']}" / re.sub(r"[^A-Za-z0-9_-]", "_", s["name"])
            try:
                counters[s["name"]] = json.loads((bot_dir / "summary.json").read_text(encoding="utf-8")).get("counters", {})
            except (OSError, ValueError):
                counters[s["name"]] = None
                health["missing_reports"].append(s["name"])
            if kind_of[s["name"]] in FOCUS_KINDS:
                health["focus_late_bids"] += _late_bids(bot_dir)
        rnd: dict[str, Any] = {"round": rr["round"], "game_id": gid, "standings": rr["standings"], "health": health}
        snap = snapshots.get(gid)
        x = None
        if not rr["standings"]:
            health["fatal"].append("serverul nu a dat un clasament final")
        if snap is None:
            health["fatal"].append("harta jocului nu a putut fi citită de la server")
        else:
            rnd["snapshot"] = snap  # kept, so the X-ray can be recomputed later with new analyses
            try:
                x, _rep = build_xray(server.log_path, gid, snap, p, record["seats"], rr["standings"],
                                     {k: v for k, v in counters.items() if v})
            except Exception as exc:
                health["fatal"].append(f"radiografia a eșuat: {type(exc).__name__}: {exc}")
                rnd["xray_error"] = traceback.format_exc(limit=8)
        rnd["xray"] = x
        judge(health, kind_of, display_of, counters, x)
        record["rounds"].append(rnd)
    record["ok"] = match.status == "done" and bool(record["rounds"]) and all(r["health"]["ok"] for r in record["rounds"])
    _write_json(out_dir / "matches" / f"{job['match_id']}.json", record)
    return record


# --------------------------------------------------------------------------- the campaign


def plan_jobs(plan: dict[str, Any], campaign_id: str) -> list[dict[str, Any]]:
    strategy = dict(base_settings().strategy)
    jobs: list[dict[str, Any]] = []
    base_params = plan.get("params") or {}
    scenarios = plan["scenarios"]
    most = max(int(sc.get("repeats", 1)) for sc in scenarios)
    for rep in range(most):  # interleave scenarios, so a campaign stopped early has covered all of them
        for sc in scenarios:
            if rep >= int(sc.get("repeats", 1)):
                continue
            roster = sc["roster"]
            for entry in roster:
                validate_spec(entry, strategy)
            teams = sum(max(1, int(e.get("count", 1))) for e in roster)
            if teams > 30:
                raise ValueError(f"scenariul {sc['name']!r} are {teams} echipe; serverul creează cel mult 30 odată")
            jobs.append({
                "match_id": f"{campaign_id}-m{len(jobs) + 1:03d}", "scenario": sc["name"], "repeat": rep + 1,
                "roster": roster, "params": merged_params({**base_params, **(sc.get("params") or {})}),
                "rounds": int(sc.get("rounds", plan.get("rounds", 1))), "teams": teams,
            })
    return jobs


def run_campaign(plan: dict[str, Any], *, parallel: int, campaign_id: str, heap_mb: int = 512,
                 stagger_s: float = 6.0, say: Any = print) -> Path:
    out_dir = LAB / campaign_id
    out_dir.mkdir(parents=True, exist_ok=True)
    jobs = plan_jobs(plan, campaign_id)
    _write_json(out_dir / "plan.json", plan)
    java = find_java()
    workers = max(1, min(parallel, len(jobs)))
    ports = _free_ports(workers)
    servers = [LabServer(port, out_dir / "server" / f"server-{port}.log", java, heap_mb) for port in ports]
    todo: queue.Queue[dict[str, Any]] = queue.Queue()
    for job in jobs:
        todo.put(job)
    lock = threading.Lock()
    done: list[dict[str, Any]] = []
    started = time.time()
    say(f"campania {campaign_id}: {len(jobs)} meciuri, {workers} în paralel, java={java}")

    def progress() -> None:
        _write_json(out_dir / "progress.json", {
            "campaign": campaign_id, "jobs": len(jobs), "done": len(done), "ok": sum(1 for r in done if r["ok"]),
            "elapsed_s": round(time.time() - started), "workers": workers,
        })

    def work(index: int, server: LabServer) -> None:
        time.sleep(index * stagger_s)  # do not boot every server and every bot in the same second
        while True:
            try:
                job = todo.get_nowait()
            except queue.Empty:
                return
            try:
                server.start()
                record = run_match(job, server, out_dir)
            except Exception as exc:  # a worker must never die silently with matches still queued
                record = {"match_id": job["match_id"], "scenario": job["scenario"], "repeat": job["repeat"],
                          "status": "error", "error": f"{type(exc).__name__}: {exc}", "ok": False, "rounds": [],
                          "trace": traceback.format_exc(limit=8)}
                _write_json(out_dir / "matches" / f"{job['match_id']}.json", record)
                server.stop()  # start from a clean server for the next job
            with lock:
                done.append(record)
                progress()
                problems = [p for r in record.get("rounds", []) for p in r["health"]["problems"]]
                warnings = [w for r in record.get("rounds", []) for w in r["health"].get("warnings", [])]
                note = "" if record["ok"] else "  LĂSAT DEOPARTE: " + "; ".join(problems[:3] or [str(record.get("error"))])
                if warnings:
                    note += "  (atenție: " + "; ".join(warnings[:2]) + ")"
                say(f"[{len(done)}/{len(jobs)}] {job['scenario']} #{job['repeat']} pe {server.port}: {record['status']}{note}")

    threads = [threading.Thread(target=work, args=(i, s)) for i, s in enumerate(servers)]
    try:
        for t in threads:
            t.start()
        for t in threads:
            t.join()
    finally:
        stoppers = [threading.Thread(target=s.stop) for s in servers]
        for t in stoppers:
            t.start()
        for t in stoppers:
            t.join()
    progress()
    summary = summarize(out_dir, focus=plan.get("focus"))
    _write_json(out_dir / "summary.json", summary)
    (out_dir / "report.md").write_text(render(summary), encoding="utf-8")
    say(f"gata în {time.time() - started:.0f} s: {out_dir / 'report.md'}")
    return out_dir


# --------------------------------------------------------------------------- aggregation


def _mean_ci(values: list[float]) -> tuple[float, float]:
    """Mean and half-width of a 95% interval (normal approximation; with few games it is wide)."""
    if not values:
        return 0.0, 0.0
    mean = statistics.fmean(values)
    if len(values) < 2:
        return mean, float("nan")
    return mean, 1.96 * statistics.stdev(values) / len(values) ** 0.5


FIELDS = (
    "score", "paid_auction", "operating_profit", "stores", "customers_first", "customers_last", "customer_ticks",
    "profit_per_customer_tick", "efficiency", "price_mean", "unit_cost_delivered", "fulfilment", "waste_share",
    "closed_share", "short_share", "empty_share", "first_sale_tick", "myopic_capture", "loss_price", "loss_stock",
    "loss_supply_premium", "end_inventory_value", "end_contract_value", "queued_expired_cost", "rating_last_mean",
    "units_per_pool", "hindsight_customers", "hindsight_cost", "hindsight_capture",
)


def load_matches(out_dir: Path) -> list[dict[str, Any]]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted((out_dir / "matches").glob("*.json"))]


def summarize(out_dir: Path, focus: str | None = None) -> dict[str, Any]:
    """The campaign in numbers: results of the focus entries, their X-ray against the winners and
    the field, and which games were left out and why."""
    matches = load_matches(out_dir)
    games: list[dict[str, Any]] = []     # one per verified round
    excluded: list[dict[str, Any]] = []
    for m in matches:
        if not m.get("rounds"):
            excluded.append({"match": m["match_id"], "scenario": m["scenario"], "why": [m.get("error") or m.get("status")]})
        for r in m.get("rounds", []):
            x = r.get("xray")
            if not r["health"]["ok"] or not x or not x.get("verified"):
                excluded.append({"match": m["match_id"], "scenario": m["scenario"], "round": r["round"],
                                 "why": r["health"]["problems"] or ["fără radiografie"]})
                continue
            games.append({"match": m["match_id"], "scenario": m["scenario"], "round": r["round"],
                          "params": m["params"], "teams": x["teams"], "auction": x["auction"], "zones": x["zones"],
                          "health": r["health"], "cheapest": x["cheapest"], "population": x["population"],
                          "stores_total": x["stores_total"], "stores_owned": x["stores_owned"]})

    def focus_rows(g: dict[str, Any]) -> list[dict[str, Any]]:
        return [t for t in g["teams"] if (t["entry"] == focus if focus else t["kind"] == "spicebot")]

    by_scenario: dict[str, list[dict[str, Any]]] = {}
    for g in games:
        by_scenario.setdefault(g["scenario"], []).append(g)

    def block(gs: list[dict[str, Any]]) -> dict[str, Any]:
        rows: list[dict[str, Any]] = []
        for g in gs:
            n = len(g["teams"])
            for me in focus_rows(g):
                # Every other team is a rival, copies of SpiceBot included: they are the closest thing
                # we have to an opponent as good as we are.
                rivals = [t for t in g["teams"] if t["team"] != me["team"]]
                if not rivals:
                    continue
                winner = max(rivals, key=lambda t: t["score"])
                top = sorted(rivals, key=lambda t: -t["score"])[: max(1, len(rivals) // 4)]
                dec = {
                    "gap": me["score"] - winner["score"],
                    "auction": winner["paid_auction"] - me["paid_auction"],
                    "portfolio": (me["customer_ticks"] - winner["customer_ticks"]) * (winner["profit_per_customer_tick"] or 0.0),
                    "efficiency": me["customer_ticks"] * ((me["profit_per_customer_tick"] or 0.0) - (winner["profit_per_customer_tick"] or 0.0)),
                }
                rows.append({
                    "match": g["match"], "teams": n, "rank": me["rank"], "dnq": bool(me["classification"]),
                    "vs_best": me["score"] / winner["score"] if winner["score"] else None,
                    "me": me, "winner": winner, "top": top, "field": rivals, "dec": dec,
                })
        if not rows:
            return {"games": 0}
        n = len(rows)

        def avg(side: str, key: str) -> float | None:
            vals = []
            for r in rows:
                group = r[side] if isinstance(r[side], list) else [r[side]]
                got = [t[key] for t in group if t.get(key) is not None]
                if got:
                    vals.append(statistics.fmean(got))
            return statistics.fmean(vals) if vals else None

        ranks = [r["rank"] for r in rows if r["rank"]]
        ratio = [r["vs_best"] for r in rows if r["vs_best"] is not None]
        beaten: dict[str, int] = {}
        for r in rows:
            for t in r["field"]:
                if t["rank"] and r["rank"] and t["rank"] < r["rank"]:
                    beaten[t["entry"]] = beaten.get(t["entry"], 0) + 1
        return {
            "games": n,
            "teams": statistics.fmean(r["teams"] for r in rows),
            "win": sum(r["rank"] == 1 for r in rows) / n,
            "top3": sum((r["rank"] or 99) <= 3 for r in rows) / n,
            "top7": sum((r["rank"] or 99) <= 7 for r in rows) / n,
            "dnq": sum(r["dnq"] for r in rows) / n,
            "rank": _mean_ci([float(x) for x in ranks]),
            "percentile": statistics.fmean(1 - (r["rank"] - 1) / max(1, r["teams"] - 1) for r in rows if r["rank"]),
            "vs_best": _mean_ci(ratio),
            "decomposition": {k: _mean_ci([r["dec"][k] for r in rows]) for k in ("gap", "auction", "portfolio", "efficiency")},
            "profile": {key: {"me": avg("me", key), "winner": avg("winner", key), "top": avg("top", key), "field": avg("field", key)}
                        for key in FIELDS},
            "beaten_by": sorted(beaten.items(), key=lambda kv: -kv[1])[:12],
            "ranks": ranks,
        }

    health = {
        "matches": len(matches), "games_ok": len(games), "games_excluded": len(excluded),
        "deadlines_missed": sum(g["health"].get("deadlines_missed") or 0 for g in games),
        "tick_gap_max_ms": max((g["health"].get("tick_gap_ms", {}).get("max") or 0) for g in games) if games else None,
        "late_ticks": sum(g["health"].get("late_ticks") or 0 for g in games),
        "ticks": sum((g["health"].get("tick_gap_ms") or {}).get("ticks") or 0 for g in games),
        "games_with_warnings": sum(1 for g in games if g["health"].get("warnings")),
        "warnings": sorted({w for g in games for w in g["health"].get("warnings", [])})[:30],
    }
    return {
        "campaign": out_dir.name, "focus": focus or "toate intrările SpiceBot", "health": health, "excluded": excluded,
        "overall": block(games), "scenarios": {name: block(gs) for name, gs in by_scenario.items()},
    }


# --------------------------------------------------------------------------- report


def _f(v: Any, digits: int = 0, pct: bool = False) -> str:
    if v is None or (isinstance(v, float) and v != v):
        return "—"
    if pct:
        return f"{100 * v:.{digits}f}%"
    if isinstance(v, (int, float)):
        return f"{v:,.{digits}f}".replace(",", " ")
    return str(v)


def _ci(pair: tuple[float, float] | list[float], digits: int = 0, pct: bool = False) -> str:
    mean, half = pair
    if half != half:
        return _f(mean, digits, pct)
    return f"{_f(mean, digits, pct)} ± {_f(half, digits, pct)}"


_LABELS = {
    "score": ("Scor (avere netă)", 0, False),
    "paid_auction": ("Plătit la licitație", 0, False),
    "operating_profit": ("Profit din operare", 0, False),
    "stores": ("Magazine", 2, False),
    "customers_first": ("Clienți la primul tick", 0, False),
    "customers_last": ("Clienți la ultimul tick", 0, False),
    "customer_ticks": ("Clienți x tick-uri", 0, False),
    "profit_per_customer_tick": ("Profit per client și tick", 2, False),
    "efficiency": ("... față de maximul teoretic", 0, True),
    "price_mean": ("Preț mediu de vânzare", 1, False),
    "unit_cost_delivered": ("Cost net per unitate primită", 2, False),
    "fulfilment": ("Cerere servită", 0, True),
    "units_per_pool": ("Unități vândute / cerere la preț zero", 0, True),
    "myopic_capture": ("Profit realizat / profit optim pe tick", 0, True),
    "loss_price": ("Pierdere din preț față de optimul pe tick", 0, False),
    "loss_stock": ("Pierdere din lipsă de stoc", 0, False),
    "loss_supply_premium": ("Cost de aprovizionare peste cel mai ieftin furnizor", 0, False),
    "waste_share": ("Marfă pierdută la livrare", 1, True),
    "closed_share": ("Tick-uri cu magazinul închis (preț peste rezervă)", 0, True),
    "short_share": ("Tick-uri sub ținta de servire", 0, True),
    "empty_share": ("Tick-uri cu raftul golit", 0, True),
    "first_sale_tick": ("Primul tick cu vânzări", 1, False),
    "end_inventory_value": ("Stoc rămas la final (valoare)", 0, False),
    "end_contract_value": ("Contracte rămase la final (valoare)", 0, False),
    "queued_expired_cost": ("Bani pierduți în cozi la furnizori", 0, False),
    "rating_last_mean": ("Rating la final", 2, False),
    "hindsight_customers": ("Retrospectiv: clienți cu cea mai bună pereche de magazine", 0, False),
    "hindsight_cost": ("Retrospectiv: cât ar fi costat acea pereche", 0, False),
    "hindsight_capture": ("Clienți obținuți / clienți posibili retrospectiv", 0, True),
}


def render(summary: dict[str, Any]) -> str:
    """The campaign report, in Romanian (team documentation), identifiers in English."""
    h = summary["health"]
    out = [
        f"# Radiografia campaniei `{summary['campaign']}`",
        "",
        f"Intrarea analizată: **{summary['focus']}**. Meciuri: {h['matches']}; jocuri verificate și folosite: "
        f"**{h['games_ok']}**; jocuri lăsate deoparte: {h['games_excluded']}.",
        "",
        "Un joc este folosit doar dacă reconstituirea lui din jurnalul serverului oficial dă, tick cu tick și la "
        "final, exact cifrele serverului și dacă toți boții au jucat fără termene ratate.",
        "",
        f"În jocurile folosite: {h['deadlines_missed']} termene ratate de boți (toate ale adversarilor, altfel jocul ar fi fost "
        f"lăsat deoparte); {h.get('late_ticks', 0)} din {h.get('ticks', 0)} tick-uri întârziate cu peste jumătate de interval "
        f"(cel mai lung: {_f(h['tick_gap_max_ms'])} ms); {h.get('games_with_warnings', 0)} jocuri cu astfel de avertismente.",
        "",
    ]

    def table(title: str, b: dict[str, Any]) -> None:
        out.append(f"## {title}")
        out.append("")
        if not b.get("games"):
            out.append("Niciun joc verificat.")
            out.append("")
            return
        out.append(f"Jocuri: {b['games']}, echipe per joc: {_f(b['teams'], 1)}.")
        out.append("")
        out.append("| Locul 1 | Primii 3 | Primii 7 | DNQ | Loc mediu | Percentilă | Scor / cel mai bun rival |")
        out.append("|---|---|---|---|---|---|---|")
        out.append(f"| {_f(b['win'], 0, True)} | {_f(b['top3'], 0, True)} | {_f(b['top7'], 0, True)} | {_f(b['dnq'], 0, True)} | "
                   f"{_ci(b['rank'], 2)} | {_f(b['percentile'], 0, True)} | {_ci(b['vs_best'], 3)} |")
        out.append("")
        d = b["decomposition"]
        out.append("De unde vine diferența față de cel mai bun rival (credite per joc; suma celor trei este diferența):")
        out.append("")
        out.append("| Diferență totală | Licitație (cât a plătit) | Portofoliu (câți clienți) | Eficiență (profit per client) |")
        out.append("|---|---|---|---|")
        out.append(f"| {_ci(d['gap'])} | {_ci(d['auction'])} | {_ci(d['portfolio'])} | {_ci(d['efficiency'])} |")
        out.append("")
        out.append("| Măsură | SpiceBot | Cel mai bun rival | Primul sfert al rivalilor | Toți rivalii |")
        out.append("|---|---|---|---|---|")
        for key in FIELDS:
            label, digits, pct = _LABELS[key]
            p = b["profile"][key]
            out.append(f"| {label} | {_f(p['me'], digits, pct)} | {_f(p['winner'], digits, pct)} | {_f(p['top'], digits, pct)} | {_f(p['field'], digits, pct)} |")
        out.append("")
        if b["beaten_by"]:
            out.append("Cine a terminat peste SpiceBot: " + ", ".join(f"`{name}` ({count})" for name, count in b["beaten_by"]) + ".")
            out.append("")

    table("Toate scenariile", summary["overall"])
    for name, b in summary["scenarios"].items():
        table(f"Scenariul `{name}`", b)
    if summary["excluded"]:
        out.append("## Jocuri lăsate deoparte")
        out.append("")
        for e in summary["excluded"]:
            out.append(f"- `{e['match']}` ({e['scenario']}): " + "; ".join(str(w) for w in e["why"][:4]))
        out.append("")
    return "\n".join(out)


# --------------------------------------------------------------------------- command line


def main() -> int:
    ap = argparse.ArgumentParser(description="Campanii paralele de meciuri reale, cu radiografie")
    sub = ap.add_subparsers(dest="cmd", required=True)
    run = sub.add_parser("run", help="joacă un plan")
    run.add_argument("--plan", required=True, help="fișier JSON cu scenarii")
    run.add_argument("--parallel", type=int, default=4)
    run.add_argument("--id", default=None)
    run.add_argument("--heap-mb", type=int, default=512)
    run.add_argument("--stagger-s", type=float, default=6.0)
    rep = sub.add_parser("report", help="recalculează raportul unei campanii din fișierele ei")
    rep.add_argument("dir")
    rep.add_argument("--focus", default=None)
    rep.add_argument("--rexray", action="store_true", help="reface întâi radiografiile din jurnalele serverelor")
    args = ap.parse_args()
    if args.cmd == "run":
        plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
        cid = args.id or time.strftime("lab-%Y%m%d-%H%M%S")
        run_campaign(plan, parallel=args.parallel, campaign_id=cid, heap_mb=args.heap_mb, stagger_s=args.stagger_s,
                     say=lambda text: print(f"{time.strftime('%H:%M:%S')}  {text}", flush=True))
        return 0
    out_dir = Path(args.dir)
    if args.rexray:
        rexray(out_dir)
    plan_path = out_dir / "plan.json"
    focus = args.focus or (json.loads(plan_path.read_text(encoding="utf-8")).get("focus") if plan_path.exists() else None)
    summary = summarize(out_dir, focus=focus)
    _write_json(out_dir / "summary.json", summary)
    (out_dir / "report.md").write_text(render(summary), encoding="utf-8")
    print(render(summary))
    return 0


if __name__ == "__main__":
    sys.exit(main())
