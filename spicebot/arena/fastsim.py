"""Fast mode: many games in the validated simulator, with an exact line-up chosen in the arena.

The simulator is SpiceBot's own engine (src/spicebot/rules/engine.py), checked tick by tick
against the real server (E2: 0 differences in 40 ticks). What it simplifies is listed in
docs/SIMULATION.md: no network latency, no rate limits, and the auction is cut in polling slices.
For a match through the real server, real HTTP and SSE, use the live mode (arena/live.py).
"""

from __future__ import annotations

import random
import statistics
import time
import traceback
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from typing import Any

from arena.core import base_settings, build_agent, game_params, make_map, map_summary, merged_params
from spicebot.core.model import AuctionRules
from spicebot.rules.engine import Limits
from spicebot.runtime.state import beliefs_from
from spicebot.sim.auction import SEQUENTIAL, ZONE_PARALLEL
from spicebot.sim.game import GameConfig, run_game

FINALISTS = 7


def expand_roster(roster: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One seat per team: ``[{"entry": label, "team": display name, "spec": {...}}, ...]``."""
    seats: list[dict[str, Any]] = []
    for entry in roster:
        count = max(1, int(entry.get("count", 1)))
        label = entry.get("label") or entry.get("name") or entry.get("kind")
        for i in range(count):
            seats.append({"entry": label, "team": label if count == 1 else f"{label} #{i + 1}", "spec": entry})
    return seats


def play_one(job: dict[str, Any]) -> dict[str, Any]:
    """One game, in a worker process. Never raises: errors come back in the record."""
    started = time.perf_counter()
    try:
        settings = base_settings()
        p = merged_params(job["params"])
        seats = job["seats"]
        seed = job["seed"]
        rng = random.Random(f"{seed}/seats")
        order = list(range(len(seats)))
        rng.shuffle(order)  # seat order changes who reaches the lock first; vary it between games
        game_map = make_map(p, len(seats), job["map_seed"])
        truth = game_params(p)
        beliefs = beliefs_from(settings.overrides, settings.priors)  # what every bot believes
        sim = settings.simulation
        rules = AuctionRules(
            int(p["startingBalance"]),
            int(p["auctionRoundDurationSeconds"]),
            int(p["auctionPollIntervalMs"]),
            int(p["auctionBidCooldownMs"]),
            int(p["auctionMaxStoresPerTeam"]),
            sim.min_bid,
            sim.max_bid,
        )
        config = GameConfig(
            params=truth,
            playing_ticks=int(p["playingTicks"]),
            rules=rules,
            auction_strategy=ZONE_PARALLEL if p["auctionStrategy"] == "ZONE_PARALLEL" else SEQUENTIAL,
            reveal_game_length=bool(p["announceLength"]),
            limits=Limits(sim.max_live_contracts, sim.max_total_contracts),
            beliefs=beliefs,
            membership_known=True,  # the server publishes zones[].storeIds since 4 December
        )
        strategy = dict(settings.strategy)
        agents = {}
        team_of = {}
        for idx in order:
            seat = seats[idx]
            agents[seat["team"]] = build_agent(seat["spec"], strategy, random.Random(f"{seed}/agent/{idx}"))
            team_of[seat["team"]] = seat
        result = run_game(game_map, agents, config, random.Random(f"{seed}/game"))
        budget = int(p["startingBalance"])
        rows = []
        for t in result.ranking():
            seat = team_of[t.team]
            rows.append({
                "team": t.team,
                "entry": seat["entry"],
                "rank": t.rank,
                "score": t.score,
                "nw": t.score / budget,
                "dnq": t.classification is not None,
                "stores": t.stores,
                "paid": t.paid_at_auction / budget,
                "revenue": t.revenue,
                "sold": t.units_sold,
                "wasted": t.units_wasted,
                "rejected": t.rejected_actions,
                "errors": t.agent_errors,
                "customers": t.customers,
            })
        return {
            "index": job["index"], "series": job["series"], "seed": seed, "rows": rows,
            "map": map_summary(game_map), "stores_owned": result.stores_owned,
            "wall_s": round(time.perf_counter() - started, 2), "error": None,
        }
    except Exception as exc:  # report, do not kill the run
        return {"index": job["index"], "series": job["series"], "seed": job["seed"], "rows": [],
                "error": f"{type(exc).__name__}: {exc}\n{traceback.format_exc(limit=6)}",
                "wall_s": round(time.perf_counter() - started, 2)}


def plan_jobs(roster: list[dict[str, Any]], params: dict[str, Any], games: int, series_len: int, seed: str) -> list[dict[str, Any]]:
    seats = expand_roster(roster)
    jobs = []
    for i in range(games):
        series = i // max(1, series_len)
        # A series plays the same map (as the three competition rounds probably will); games differ.
        jobs.append({"index": i, "series": series, "seed": f"{seed}/g{i}", "map_seed": f"{seed}/s{series}",
                     "seats": seats, "params": params})
    return jobs


def _q(values: list[float], q: float) -> float:
    s = sorted(values)
    if not s:
        return 0.0
    k = (len(s) - 1) * q
    lo, hi = int(k), min(len(s) - 1, int(k) + 1)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def summarize(records: list[dict[str, Any]], roster: list[dict[str, Any]], series_len: int) -> dict[str, Any]:
    ok = [r for r in records if not r.get("error")]
    teams_per_game = len(expand_roster(roster))
    by_entry: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for rec in ok:
        for row in rec["rows"]:
            by_entry[row["entry"]].append(row)
    entries = []
    for label, rows in by_entry.items():
        n = len(rows)
        nws = [r["nw"] for r in rows]
        mean_nw = statistics.fmean(nws)
        ci = 1.96 * statistics.stdev(nws) / n ** 0.5 if n > 1 else 0.0
        entries.append({
            "entry": label,
            "games": n,
            "win": sum(r["rank"] == 1 for r in rows) / n,
            "top3": sum(r["rank"] <= 3 for r in rows) / n,
            "top7": sum(r["rank"] <= FINALISTS for r in rows) / n,
            "dnq": sum(r["dnq"] for r in rows) / n,
            "rank": statistics.fmean(r["rank"] for r in rows),
            "rank_median": statistics.median(r["rank"] for r in rows),
            "nw": mean_nw, "nw_ci": ci,
            "nw_worst": min(nws), "nw_median": statistics.median(nws), "nw_best": max(nws),
            "nw_p10": _q(nws, 0.1),
            "stores": statistics.fmean(r["stores"] for r in rows),
            "paid": statistics.fmean(r["paid"] for r in rows),
            "waste": (sum(r["wasted"] for r in rows) / max(1, sum(r["sold"] + r["wasted"] for r in rows))),
            "rejected": sum(r["rejected"] for r in rows) / n,
            "errors": sum(r["errors"] for r in rows),
        })
    entries.sort(key=lambda e: e["rank"])

    # Series of `series_len` games ranked as in the competition: teams classified in every round
    # first, then by total score.
    series: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for rec in ok:
        series[rec["series"]].append(rec)
    series_rows: dict[str, list[int]] = defaultdict(list)
    series_dnq: dict[str, int] = defaultdict(int)
    complete = 0
    for games in series.values():
        if len(games) < series_len:
            continue
        complete += 1
        total: dict[str, int] = defaultdict(int)
        clean: dict[str, bool] = defaultdict(lambda: True)
        entry_of: dict[str, str] = {}
        for g in games:
            for row in g["rows"]:
                total[row["team"]] += row["score"]
                clean[row["team"]] &= not row["dnq"]
                entry_of[row["team"]] = row["entry"]
        ranked = sorted(total, key=lambda t: (not clean[t], -total[t]))
        for pos, team in enumerate(ranked, 1):
            series_rows[entry_of[team]].append(pos)
            if not clean[team]:
                series_dnq[entry_of[team]] += 1
    series_table = [
        {
            "entry": e,
            "series": len(pos),
            "win": sum(p == 1 for p in pos) / len(pos),
            "top7": sum(p <= FINALISTS for p in pos) / len(pos),
            "rank": statistics.fmean(pos),
            "with_dnq": series_dnq[e] / len(pos),
        }
        for e, pos in series_rows.items() if pos
    ]
    series_table.sort(key=lambda r: r["rank"])

    games_view = [
        {"index": r["index"], "series": r["series"], "error": r.get("error"),
         "map": r.get("map"), "stores_owned": r.get("stores_owned"),
         "rows": [{k: row[k] for k in ("team", "entry", "rank", "score", "nw", "dnq", "stores", "paid")} for row in r["rows"]]}
        for r in sorted(records, key=lambda r: r["index"])
    ]
    return {
        "teams": teams_per_game,
        "games_ok": len(ok),
        "games_failed": len(records) - len(ok),
        "entries": entries,
        "series_len": series_len,
        "series_complete": complete,
        "series": series_table,
        "games": games_view,
        "map": ok[0]["map"] if ok else None,
    }


class SimJob:
    """A tournament running in a process pool; the HTTP server polls ``state()``."""

    def __init__(self, job_id: str, roster: list[dict[str, Any]], params: dict[str, Any], games: int,
                 series_len: int, seed: str, workers: int) -> None:
        self.id = job_id
        self.roster, self.params, self.games, self.series_len, self.seed = roster, params, games, series_len, seed
        self.workers = workers
        self.done = 0
        self.records: list[dict[str, Any]] = []
        self.status = "running"
        self.error: str | None = None
        self.started = time.time()
        self.finished: float | None = None
        self.summary: dict[str, Any] | None = None
        self._cancel = False

    def cancel(self) -> None:
        self._cancel = True

    def run(self) -> None:
        try:
            jobs = plan_jobs(self.roster, self.params, self.games, self.series_len, self.seed)
            with ProcessPoolExecutor(max_workers=self.workers) as pool:
                futures = [pool.submit(play_one, j) for j in jobs]
                for fut in as_completed(futures):
                    self.records.append(fut.result())
                    self.done += 1
                    if self.done % max(1, self.games // 20) == 0 or self.done == self.games:
                        self.summary = summarize(self.records, self.roster, self.series_len)
                    if self._cancel:
                        for f in futures:
                            f.cancel()
                        self.status = "cancelled"
                        break
            self.summary = summarize(self.records, self.roster, self.series_len)
            if self.status == "running":
                self.status = "done"
        except Exception as exc:
            self.status = "error"
            self.error = f"{type(exc).__name__}: {exc}\n{traceback.format_exc(limit=6)}"
        finally:
            self.finished = time.time()

    def state(self) -> dict[str, Any]:
        return {
            "id": self.id, "mode": "sim", "status": self.status, "error": self.error,
            "done": self.done, "games": self.games,
            "elapsed_s": round((self.finished or time.time()) - self.started, 1),
            "roster": self.roster, "params": merged_params(self.params), "series_len": self.series_len,
            "summary": self.summary,
        }
