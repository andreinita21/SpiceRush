"""Tournaments: many simulated games, identical for every contender, summarised per bot.

* A *contender* is a strategy configuration under test (our bot, or a variant of it). Every
  contender plays exactly the same games: same scenario, map, opponents, seats and random
  streams. Differences between contenders are therefore paired, which removes most of the noise.
* Games are grouped in *series* that keep the same teams, like the rounds of the competition.
  A series is ranked the way the organizers combine rounds: teams classified in every round
  first, then by total score.
* Everything is derived from one master seed, and nothing depends on how many worker processes
  run the games.
"""

from __future__ import annotations

import math
import multiprocessing
import os
import random
import statistics
import time
import traceback
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass, field
from typing import Any

from spicebot.config import SimulationSettings
from spicebot.core.model import Agent
from spicebot.rules.formulas import GameParams
from spicebot.sim.game import run_game
from spicebot.sim.mapgen import generate_map
from spicebot.sim.opponents import ALL_GROUPS, all_opponents
from spicebot.sim.scenarios import Family, draw_scenario, draw_teams
from spicebot.strategy.registry import make_agent_from

HERO = "hero"
CLONE = "clone"
OPPONENT = "opponent"


@dataclass(frozen=True, slots=True)
class GamePlan:
    """One game, fully determined except for who sits in the contender's seat."""

    index: int
    series: int
    family: Family
    seed: str
    teams: int
    #: What plays in each seat: :data:`HERO`, :data:`CLONE` or the name of an opponent.
    seats: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class GameTask:
    plan: GamePlan
    contender: str
    strategy: dict[str, Any]
    sim: SimulationSettings
    beliefs: GameParams


@dataclass(slots=True)
class TeamRow:
    team: str
    agent: str
    role: str
    score: int
    rank: int
    classified: bool
    stores: int
    paid: int
    revenue: int
    units_sold: int
    units_wasted: int
    short_store_ticks: int
    rejected_actions: int
    refused_bids: int
    agent_errors: int
    decisions: int
    decision_ms_total: float
    decision_ms_max: float
    customers: float = 0.0


@dataclass(slots=True)
class GameRecord:
    index: int
    series: int
    family: str
    contender: str
    seed: str
    teams: int
    playing_ticks: int = 0
    auction_strategy: str = ""
    reveal_game_length: bool = False
    starting_balance: int = 0
    stores_total: int = 0
    stores_owned: int = 0
    population: int = 0
    rows: list[TeamRow] = field(default_factory=list)
    hero_decision_ms: list[float] = field(default_factory=list)
    wall_s: float = 0.0
    error: str | None = None

    @property
    def hero(self) -> TeamRow:
        return next(r for r in self.rows if r.role == HERO)


# --------------------------------------------------------------------------- planning


def team_name(seat: int) -> str:
    return f"T{seat + 1:02d}"


def _seats(family: Family, teams: int, opponents: Sequence[str], rng: random.Random) -> tuple[str, ...]:
    """One hero, the family's clones, and opponents of as many different kinds as possible."""
    others = teams - 1
    clones = min(family.clones, others) if opponents else others
    pool = list(opponents)
    rng.shuffle(pool)
    field_ = pool[: others - clones]
    while opponents and len(field_) < others - clones:  # more seats than kinds: repeat at random
        field_.append(rng.choice(opponents))
    seats = [HERO, *([CLONE] * clones), *field_]
    rng.shuffle(seats)
    return tuple(seats)


def plan_games(
    families: Sequence[Family],
    *,
    games: int,
    series_len: int,
    seed: int | str,
    sim: SimulationSettings,
    opponents: Sequence[str],
) -> list[GamePlan]:
    """``games`` games per family. Games ``k * series_len ... (k + 1) * series_len - 1`` of a family
    form series ``k`` and share the team count and the line-up."""
    plans: list[GamePlan] = []
    names = sorted(opponents)
    for family in families:
        for index in range(games):
            series = index // max(1, series_len)
            series_rng = random.Random(f"{seed}/{family.name}/series/{series}")
            teams = draw_teams(family, sim, series_rng)
            seats = _seats(family, teams, names, series_rng)
            plans.append(GamePlan(index, series, family, f"{seed}/{family.name}/game/{index}", teams, seats))
    return plans


# --------------------------------------------------------------------------- playing


def play(task: GameTask) -> GameRecord:
    """Run one game (in a worker process). Never raises: a failure is reported in the record."""
    plan = task.plan
    record = GameRecord(plan.index, plan.series, plan.family.name, task.contender, plan.seed, plan.teams)
    started = time.perf_counter()
    try:
        scenario = draw_scenario(
            plan.family,
            teams=plan.teams,
            sim=task.sim,
            beliefs=task.beliefs,
            rng=random.Random(f"{plan.seed}/scenario"),
        )
        game_map = generate_map(scenario.map_spec, random.Random(f"{plan.seed}/map"))
        kinds = {s for s in plan.seats if s not in (HERO, CLONE)}
        registry = all_opponents() if kinds else {}
        if not kinds <= registry.keys():  # a held-out opponent is seated: only then is that set loaded
            registry = all_opponents(ALL_GROUPS)
        agents: dict[str, Agent] = {}
        roles: dict[str, str] = {}
        labels: dict[str, str] = {}
        for seat, kind in enumerate(plan.seats):
            team = team_name(seat)
            if kind in (HERO, CLONE):
                agents[team] = make_agent_from(task.strategy)
                roles[team], labels[team] = kind, task.contender if kind == HERO else CLONE
            else:
                agents[team] = registry[kind](random.Random(f"{plan.seed}/agent/{team}"))
                roles[team], labels[team] = OPPONENT, kind
        hero_team = next(t for t, role in roles.items() if role == HERO)
        result = run_game(
            game_map, agents, scenario.config, random.Random(f"{plan.seed}/game"), track=(hero_team,)
        )
        record.playing_ticks = scenario.config.playing_ticks
        record.auction_strategy = scenario.config.auction_strategy
        record.reveal_game_length = scenario.config.reveal_game_length
        record.starting_balance = scenario.config.rules.starting_balance
        record.stores_total, record.stores_owned = result.stores_total, result.stores_owned
        record.population = result.population
        record.hero_decision_ms = result.teams[hero_team].decision_samples
        record.rows = [
            TeamRow(
                team=t.team,
                agent=labels[t.team],
                role=roles[t.team],
                score=t.score,
                rank=t.rank,
                classified=t.classification is None,
                stores=t.stores,
                paid=t.paid_at_auction,
                revenue=t.revenue,
                units_sold=t.units_sold,
                units_wasted=t.units_wasted,
                short_store_ticks=t.short_store_ticks,
                rejected_actions=t.rejected_actions,
                refused_bids=t.refused_bids,
                agent_errors=t.agent_errors,
                decisions=t.decisions,
                decision_ms_total=t.decision_ms_total,
                decision_ms_max=t.decision_ms_max,
                customers=t.customers,
            )
            for t in result.ranking()
        ]
    except Exception as exc:  # a simulator bug must be visible in the report, not kill the run
        record.error = f"{type(exc).__name__}: {exc}\n{traceback.format_exc(limit=8)}"
    record.wall_s = time.perf_counter() - started
    return record


def resolve_workers(requested: int, tasks: int) -> int:
    """``0`` means one worker per CPU core; never more workers than tasks."""
    wanted = requested if requested > 0 else (os.cpu_count() or 1)
    return max(1, min(wanted, tasks))


def run_tasks(
    tasks: Sequence[GameTask],
    *,
    workers: int,
    progress: Callable[[int, int], None] | None = None,
) -> list[GameRecord]:
    """Play every task and return the records in task order."""
    records: list[GameRecord] = []
    count = resolve_workers(workers, len(tasks))
    if count <= 1:
        results: Iterable[GameRecord] = map(play, tasks)
        return _collect(results, len(tasks), progress, records)
    # "spawn" gives every worker a clean interpreter on every platform.
    with ProcessPoolExecutor(max_workers=count, mp_context=multiprocessing.get_context("spawn")) as pool:
        return _collect(pool.map(play, tasks, chunksize=1), len(tasks), progress, records)


def _collect(
    results: Iterable[GameRecord],
    total: int,
    progress: Callable[[int, int], None] | None,
    records: list[GameRecord],
) -> list[GameRecord]:
    for record in results:
        records.append(record)
        if progress is not None:
            progress(len(records), total)
    return records


def run_tournament(
    *,
    contenders: Mapping[str, Mapping[str, Any]],
    families: Sequence[Family],
    games: int,
    seed: int | str,
    sim: SimulationSettings,
    beliefs: GameParams,
    series_len: int,
    opponents: Sequence[str] | None = None,
    workers: int | None = None,
    progress: Callable[[int, int], None] | None = None,
) -> list[GameRecord]:
    """Play ``games`` games per family for every contender (name -> ``[strategy]`` table)."""
    names = sorted(all_opponents()) if opponents is None else list(opponents)
    plans = plan_games(families, games=games, series_len=series_len, seed=seed, sim=sim, opponents=names)
    tasks = [
        GameTask(plan, name, _plain(strategy), sim, beliefs)
        for plan in plans
        for name, strategy in contenders.items()
    ]
    return run_tasks(tasks, workers=sim.workers if workers is None else workers, progress=progress)


def _plain(value: Any) -> Any:
    """Deep copy into plain dicts and lists, so the value can cross a process boundary."""
    if isinstance(value, Mapping):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_plain(v) for v in value]
    return value


# --------------------------------------------------------------------------- statistics


def describe(values: Sequence[float]) -> dict[str, float]:
    """Mean, spread and a 95% interval half-width for the mean (normal approximation)."""
    n = len(values)
    if n == 0:
        return {"n": 0}
    ordered = sorted(values)
    sd = statistics.stdev(ordered) if n > 1 else 0.0
    return {
        "n": n,
        "mean": statistics.fmean(ordered),
        "median": statistics.median(ordered),
        "min": ordered[0],
        "max": ordered[-1],
        "sd": sd,
        "ci95": 1.96 * sd / math.sqrt(n),
    }


def quantile(ordered: Sequence[float], q: float) -> float:
    """Nearest-rank quantile of an already sorted sequence."""
    if not ordered:
        return math.nan
    return ordered[min(len(ordered) - 1, max(0, math.ceil(q * len(ordered)) - 1))]


def _rate(hits: int, total: int) -> float:
    return hits / total if total else math.nan


def rank_percentile(rank: int, teams: int) -> float:
    """1.0 for first place, 0.0 for last, comparable across fields of different sizes."""
    return 1.0 if teams <= 1 else (teams - rank) / (teams - 1)


def _row_metrics(rows: Sequence[tuple[TeamRow, GameRecord]], *, finalists: int) -> dict[str, Any]:
    n = len(rows)
    if n == 0:
        return {"games": 0}
    ranks = [row.rank for row, _ in rows]
    decisions = sum(row.decisions for row, _ in rows)
    sold = sum(row.units_sold for row, _ in rows)
    wasted = sum(row.units_wasted for row, _ in rows)
    store_ticks = sum(row.stores * game.playing_ticks for row, game in rows)
    # Two halves of a result: what the auction secured, and what was earned per customer served.
    portfolio = [row.customers * game.teams / game.population for row, game in rows if game.population]
    efficiency = [
        (row.score - game.starting_balance + row.paid) / (row.customers * game.playing_ticks)
        for row, game in rows
        if row.customers > 0 and game.playing_ticks
    ]
    return {
        "games": n,
        "win_rate": _rate(sum(r == 1 for r in ranks), n),
        "top3_rate": _rate(sum(r <= 3 for r in ranks), n),
        "top5_rate": _rate(sum(r <= 5 for r in ranks), n),
        "finalist_rate": _rate(sum(r <= finalists for r in ranks), n),
        "dnq_rate": _rate(sum(not row.classified for row, _ in rows), n),
        "rank": describe(ranks),
        "rank_percentile": describe([rank_percentile(row.rank, game.teams) for row, game in rows]),
        "score": describe([row.score for row, _ in rows]),
        # Net worth as a multiple of the starting budget: comparable across scenarios.
        "multiple": describe([row.score / game.starting_balance for row, game in rows]),
        "stores_mean": statistics.fmean(row.stores for row, _ in rows),
        # Customers won at the auction relative to an equal split of the population (1.0 = fair share).
        "portfolio_mean": statistics.fmean(portfolio) if portfolio else math.nan,
        # Operating profit per customer and tick (auction payments excluded).
        "efficiency_mean": statistics.fmean(efficiency) if efficiency else math.nan,
        "paid_share_mean": statistics.fmean(row.paid / game.starting_balance for row, game in rows),
        "wasted_share": _rate(wasted, sold + wasted),
        "short_store_tick_share": _rate(sum(row.short_store_ticks for row, _ in rows), store_ticks),
        "rejected_actions": sum(row.rejected_actions for row, _ in rows),
        "refused_bids": sum(row.refused_bids for row, _ in rows),
        "agent_errors": sum(row.agent_errors for row, _ in rows),
        "decision_ms_mean": _rate(int(sum(row.decision_ms_total for row, _ in rows) * 1000), decisions)
        / 1000,
        "decision_ms_max": max(row.decision_ms_max for row, _ in rows),
    }


def _decision_times(records: Sequence[GameRecord]) -> dict[str, float]:
    samples = sorted(ms for record in records for ms in record.hero_decision_ms)
    if not samples:
        return {"n": 0}
    return {
        "n": len(samples),
        "mean": statistics.fmean(samples),
        "p50": quantile(samples, 0.50),
        "p95": quantile(samples, 0.95),
        "p99": quantile(samples, 0.99),
        "max": samples[-1],
    }


def series_standings(games: Sequence[GameRecord]) -> list[tuple[str, int, bool]]:
    """Combined standings of one series as (team, total score, classified in every game), ordered
    like the competition: teams without any DNQ first, then by total score."""
    total: dict[str, int] = defaultdict(int)
    clean: dict[str, bool] = defaultdict(lambda: True)
    for game in games:
        for row in game.rows:
            total[row.team] += row.score
            clean[row.team] = clean[row.team] and row.classified
    return sorted(((t, total[t], clean[t]) for t in total), key=lambda x: (not x[2], -x[1], x[0]))


def _series_metrics(records: Sequence[GameRecord], *, series_len: int, finalists: int) -> dict[str, Any]:
    by_series: dict[tuple[str, int], list[GameRecord]] = defaultdict(list)
    for record in records:
        by_series[(record.family, record.series)].append(record)
    ranks: list[int] = []
    percentiles: list[float] = []
    with_dnq = 0
    for games in by_series.values():
        if len(games) != series_len:
            continue  # an incomplete trailing series says nothing about the combined standing
        standings = series_standings(games)
        hero_team = games[0].hero.team
        position = next(i for i, (team, _, _) in enumerate(standings, 1) if team == hero_team)
        ranks.append(position)
        percentiles.append(rank_percentile(position, len(standings)))
        with_dnq += not next(clean for team, _, clean in standings if team == hero_team)
    n = len(ranks)
    if n == 0:
        return {"series": 0, "series_len": series_len}
    return {
        "series": n,
        "series_len": series_len,
        "win_rate": _rate(sum(r == 1 for r in ranks), n),
        "top3_rate": _rate(sum(r <= 3 for r in ranks), n),
        "finalist_rate": _rate(sum(r <= finalists for r in ranks), n),
        "with_dnq_rate": _rate(with_dnq, n),
        "rank": describe(ranks),
        "rank_percentile": describe(percentiles),
    }


def _paired(base: Sequence[GameRecord], other: Sequence[GameRecord]) -> dict[str, Any]:
    """How ``other`` did against ``base`` on the very same games."""
    index = {(g.family, g.index): g for g in base}
    multiples: list[float] = []
    ranks: list[float] = []
    better = worse = 0
    for game in other:
        twin = index.get((game.family, game.index))
        if twin is None:
            continue
        a, b = twin.hero, game.hero
        multiples.append((b.score - a.score) / game.starting_balance)
        ranks.append(b.rank - a.rank)
        # Rank is what the competition rewards; score breaks ties between equal ranks.
        key_a, key_b = (a.rank, -a.score), (b.rank, -b.score)
        better += key_b < key_a
        worse += key_b > key_a
    return {
        "games": len(multiples),
        "better": better,
        "worse": worse,
        "equal": len(multiples) - better - worse,
        "multiple_delta": describe(multiples),
        "rank_delta": describe(ranks),
    }


def summarize(records: Sequence[GameRecord], *, series_len: int, finalists: int) -> dict[str, Any]:
    """Everything a report needs, as plain JSON-serialisable data."""
    failed = [r for r in records if r.error]
    good = [r for r in records if not r.error]
    contenders = list(dict.fromkeys(r.contender for r in records))
    families = list(dict.fromkeys(r.family for r in records))
    out: dict[str, Any] = {
        "games_played": len(good),
        "games_failed": len(failed),
        "failures": [{"family": r.family, "index": r.index, "error": r.error} for r in failed[:20]],
        "wall_s_total": sum(r.wall_s for r in records),
        "contenders": {},
        "field": {},
        "paired": {},
    }
    for name in contenders:
        mine = [r for r in good if r.contender == name]
        groups: dict[str, list[GameRecord]] = {"all": mine}
        for family in families:
            groups[family] = [r for r in mine if r.family == family]
        by_length: dict[str, list[GameRecord]] = defaultdict(list)
        for r in mine:
            by_length[str(r.playing_ticks)].append(r)
        out["contenders"][name] = {
            "by_family": {
                label: {
                    **_row_metrics([(r.hero, r) for r in games], finalists=finalists),
                    "decision_ms": _decision_times(games),
                    "series": _series_metrics(games, series_len=series_len, finalists=finalists),
                    "stores_owned_share": _rate(
                        sum(r.stores_owned for r in games), sum(r.stores_total for r in games)
                    ),
                }
                for label, games in groups.items()
                if games
            },
            "by_playing_ticks": {
                ticks: _row_metrics([(r.hero, r) for r in games], finalists=finalists)
                for ticks, games in sorted(by_length.items(), key=lambda kv: int(kv[0]))
            },
        }
        per_agent: dict[str, list[tuple[TeamRow, GameRecord]]] = defaultdict(list)
        for r in mine:
            for row in r.rows:
                per_agent[row.agent].append((row, r))
        out["field"][name] = dict(
            sorted(
                ((agent, _row_metrics(rows, finalists=finalists)) for agent, rows in per_agent.items()),
                key=lambda kv: -kv[1]["rank_percentile"]["mean"],
            )
        )
    base = contenders[0] if contenders else None
    for name in contenders[1:]:
        out["paired"][f"{name} vs {base}"] = _paired(
            [r for r in good if r.contender == base], [r for r in good if r.contender == name]
        )
    return out


# --------------------------------------------------------------------------- report


def _pct(value: float) -> str:
    return "-" if value != value else f"{100 * value:.0f}%"


def _table(header: Sequence[str], rows: Iterable[Sequence[str]]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    lines.extend("| " + " | ".join(row) + " |" for row in rows)
    return lines


def render(summary: Mapping[str, Any]) -> str:
    """Markdown tables for the terminal and for docs/BENCHMARKS.md."""
    lines: list[str] = []
    lines.append(
        f"Games played: {summary['games_played']}, failed: {summary['games_failed']}, "
        f"simulation time: {summary['wall_s_total']:.0f} s (summed over workers)"
    )
    for failure in summary["failures"]:
        lines.append(f"FAILED {failure['family']}#{failure['index']}: {failure['error'].splitlines()[0]}")

    lines += ["", "### Per game", ""]
    rows = []
    for name, data in summary["contenders"].items():
        for family, m in data["by_family"].items():
            rows.append(
                [
                    name,
                    family,
                    str(m["games"]),
                    _pct(m["win_rate"]),
                    _pct(m["top3_rate"]),
                    _pct(m["finalist_rate"]),
                    _pct(m["dnq_rate"]),
                    f"{m['rank']['mean']:.1f}",
                    f"{m['rank']['median']:.0f}",
                    f"{m['rank_percentile']['mean']:.2f}",
                    f"{m['multiple']['mean']:.2f} ± {m['multiple']['ci95']:.2f}",
                    f"{m['multiple']['min']:.2f}",
                    f"{m['stores_mean']:.2f}",
                    f"{m['portfolio_mean']:.2f}",
                    f"{m['efficiency_mean']:.2f}",
                    _pct(m["paid_share_mean"]),
                    str(m["rejected_actions"]),
                    str(m["agent_errors"]),
                    f"{m['decision_ms'].get('p95', math.nan):.2f}",
                    f"{m['decision_ms'].get('max', math.nan):.1f}",
                ]
            )
    lines += _table(
        [
            "contender",
            "family",
            "games",
            "win",
            "top 3",
            "finalist",
            "DNQ",
            "rank mean",
            "median",
            "percentile",
            "net worth / budget",
            "worst",
            "stores",
            "portfolio",
            "profit / customer-tick",
            "paid",
            "rejected",
            "errors",
            "p95 ms",
            "max ms",
        ],
        rows,
    )

    lines += ["", "### Per game length", ""]
    rows = []
    for name, data in summary["contenders"].items():
        for ticks, m in data["by_playing_ticks"].items():
            rows.append(
                [
                    name,
                    ticks,
                    str(m["games"]),
                    _pct(m["win_rate"]),
                    _pct(m["top3_rate"]),
                    _pct(m["dnq_rate"]),
                    f"{m['rank']['mean']:.1f}",
                    f"{m['rank_percentile']['mean']:.2f}",
                    f"{m['multiple']['mean']:.2f} ± {m['multiple']['ci95']:.2f}",
                ]
            )
    lines += _table(
        [
            "contender",
            "ticks",
            "games",
            "win",
            "top 3",
            "DNQ",
            "rank mean",
            "percentile",
            "net worth / budget",
        ],
        rows,
    )

    lines += ["", "### Per series (rounds combined like the competition)", ""]
    rows = []
    for name, data in summary["contenders"].items():
        for family, m in data["by_family"].items():
            s = m["series"]
            if not s["series"]:
                continue
            rows.append(
                [
                    name,
                    family,
                    f"{s['series']} x {s['series_len']}",
                    _pct(s["win_rate"]),
                    _pct(s["top3_rate"]),
                    _pct(s["finalist_rate"]),
                    _pct(s["with_dnq_rate"]),
                    f"{s['rank']['mean']:.1f}",
                    f"{s['rank']['max']:.0f}",
                ]
            )
    lines += _table(
        [
            "contender",
            "family",
            "series",
            "win",
            "top 3",
            "finalist",
            "with a DNQ",
            "rank mean",
            "worst rank",
        ],
        rows,
    )

    for label, p in summary["paired"].items():
        lines += ["", f"### Paired comparison: {label}", ""]
        d, r = p["multiple_delta"], p["rank_delta"]
        lines += _table(
            ["games", "better", "worse", "equal", "Δ net worth / budget", "Δ rank"],
            [
                [
                    str(p["games"]),
                    str(p["better"]),
                    str(p["worse"]),
                    str(p["equal"]),
                    f"{d.get('mean', math.nan):+.3f} ± {d.get('ci95', math.nan):.3f}",
                    f"{r.get('mean', math.nan):+.2f} ± {r.get('ci95', math.nan):.2f}",
                ]
            ],
        )

    for name, agents in summary["field"].items():
        lines += ["", f"### Field (games of contender {name})", ""]
        rows = [
            [
                agent,
                str(m["games"]),
                _pct(m["win_rate"]),
                _pct(m["top3_rate"]),
                _pct(m["dnq_rate"]),
                f"{m['rank']['mean']:.1f}",
                f"{m['rank_percentile']['mean']:.2f}",
                f"{m['multiple']['mean']:.2f}",
                f"{m['stores_mean']:.2f}",
                f"{m['portfolio_mean']:.2f}",
                f"{m['efficiency_mean']:.2f}",
                _pct(m["paid_share_mean"]),
                _pct(m["wasted_share"]),
                f"{m['rejected_actions'] / m['games']:.1f}",
                str(m["agent_errors"]),
                f"{m['decision_ms_mean']:.2f}",
            ]
            for agent, m in agents.items()
        ]
        lines += _table(
            [
                "agent",
                "games",
                "win",
                "top 3",
                "DNQ",
                "rank mean",
                "percentile",
                "net worth / budget",
                "stores",
                "portfolio",
                "profit / customer-tick",
                "paid",
                "wasted",
                "rejected / game",
                "errors",
                "ms / decision",
            ],
            rows,
        )
    return "\n".join(lines)


def records_as_json(records: Sequence[GameRecord]) -> list[dict[str, Any]]:
    """Per-game results without the bulky timing samples."""
    out = []
    for record in records:
        data = asdict(record)
        data.pop("hero_decision_ms")
        out.append(data)
    return out
