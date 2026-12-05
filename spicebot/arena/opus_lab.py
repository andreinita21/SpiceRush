"""Opus lab: simulated games whose fields are made of opponents, for building and measuring the
Opus bots without SpiceBot in the room.

    python -m arena.opus_lab run --seat opus-apex --family organizers --games 40 --out var/opus/a.json
    python -m arena.opus_lab run --variant base=opus-panther --variant hi='{"name": "opus-panther",
        "set": {"prior_ticks": 500}}' --family organizers --games 60 --out var/opus/duel.json
    python -m arena.opus_lab report var/opus/a.json [more.json ...]

* ``--seat SPEC`` (repeatable): a team that plays in every game. ``--variant LABEL=SPEC``
  (repeatable): every game is played once per variant, the variant in the same seat; everything
  else (map, line-up, seats, random streams) is identical, so differences are paired.
* The rest of the field is drawn from ``--pool`` groups (default: the development opponents), as
  many different kinds as possible, fixed per series.
* A SPEC is an opponent name, or JSON: ``{"name": ..., "set": {attribute: value}, "label": ...}``
  for an opponent (``set`` overrides its class attributes), or ``{"kind": "spicebot", "strategy":
  "enhanced_v2"}`` for SpiceBot (only for final measurements; the Opus bots are not tuned against it).
* ``--shard I/N`` (or ``I,J,K/N``) plays the games whose position modulo N is listed, so several
  machines can share a run; the ``report`` command merges the files.
"""

from __future__ import annotations

import argparse
import json
import math
import multiprocessing
import os
import random
import statistics
import sys
import time
import traceback
from collections import defaultdict
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path
from typing import Any

PROJECT = Path(__file__).resolve().parent.parent
FINALISTS = 7
DEV_GROUPS = ("bidders", "traders", "strategists")


# --------------------------------------------------------------------------- specs


def parse_spec(text: str) -> dict[str, Any]:
    text = text.strip()
    spec = json.loads(text) if text.startswith("{") else {"name": text}
    spec.setdefault("kind", "opponent")
    spec.setdefault("label", spec.get("name") or spec.get("strategy") or spec["kind"])
    return spec


def build(spec: dict[str, Any], rng: random.Random) -> Any:
    from spicebot.sim.opponents import ALL_GROUPS, all_opponents

    if spec["kind"] == "opponent":
        registry = all_opponents(ALL_GROUPS)
        agent = registry[spec["name"]](rng)
        for key, value in (spec.get("set") or {}).items():
            if not hasattr(agent, key):
                raise ValueError(f"{spec['name']} has no attribute {key!r}")
            setattr(agent, key, value)
        return agent
    from arena.core import base_settings, build_agent

    return build_agent(spec, dict(base_settings().strategy), rng)


# --------------------------------------------------------------------------- planning


def plan(args: argparse.Namespace) -> list[dict[str, Any]]:
    from spicebot.sim.opponents import all_opponents

    pool = sorted(all_opponents(tuple(args.pool)))
    seats = [parse_spec(s) for s in args.seat]
    variants = [(label, parse_spec(spec)) for label, spec in (v.split("=", 1) for v in args.variant)]
    for label, spec in variants:
        spec["label"] = label
    jobs: list[dict[str, Any]] = []
    for family in args.family:
        for index in range(args.games):
            series = index // args.series
            rng = random.Random(f"{args.seed}/{family}/series/{series}")
            fixed = len(seats) + (1 if variants else 0)
            others = max(0, args.teams - fixed)
            kinds = list(pool)
            rng.shuffle(kinds)
            field = kinds[:others]
            while len(field) < others:
                field.append(rng.choice(pool))
            for label, spec in variants or [(None, None)]:
                line_up = [*seats, *([spec] if spec is not None else []), *[parse_spec(k) for k in field]]
                jobs.append(
                    {
                        "family": family,
                        "index": index,
                        "series": series,
                        "seed": f"{args.seed}/{family}/game/{index}",
                        "variant": label,
                        "line_up": line_up,
                        "map": args.map,
                        "teams": args.teams,
                        "ticks": args.ticks,
                    }
                )
    if args.shard:
        mine, n = args.shard.split("/")
        keep = {int(x) for x in mine.split(",")}
        jobs = [j for k, j in enumerate(jobs) if k % int(n) in keep]
    return jobs


# --------------------------------------------------------------------------- playing


def play(job: dict[str, Any]) -> dict[str, Any]:
    from arena.core import default_map
    from spicebot.config import load_settings
    from spicebot.runtime.state import beliefs_from
    from spicebot.sim.game import run_game
    from spicebot.sim.mapgen import generate_map
    from spicebot.sim.scenarios import draw_scenario, load_families

    started = time.perf_counter()
    record: dict[str, Any] = {k: job[k] for k in ("family", "index", "series", "seed", "variant")}
    try:
        settings = load_settings("simulation", config_dir=PROJECT / "config", require_server=False)
        families = load_families(PROJECT / "config")
        family = replace(families[job["family"]], clones=0)
        if job.get("ticks"):
            family = replace(family, playing_ticks=tuple(job["ticks"]))
        beliefs = beliefs_from(settings.overrides, settings.priors)
        line_up = job["line_up"]
        teams = len(line_up)
        scenario = draw_scenario(
            family,
            teams=teams,
            sim=settings.simulation,
            beliefs=beliefs,
            rng=random.Random(f"{job['seed']}/scenario"),
        )
        if job["map"] == "default":
            game_map = default_map()
        else:
            game_map = generate_map(scenario.map_spec, random.Random(f"{job['seed']}/map"))
        order = list(range(teams))
        random.Random(f"{job['seed']}/seats").shuffle(order)
        agents: dict[str, Any] = {}
        label_of: dict[str, str] = {}
        for seat in order:
            team = f"T{seat + 1:02d}"
            spec = line_up[seat]
            agents[team] = build(spec, random.Random(f"{job['seed']}/agent/{seat}"))
            label_of[team] = spec["label"]
        result = run_game(game_map, agents, scenario.config, random.Random(f"{job['seed']}/game"))
        budget = scenario.config.rules.starting_balance
        record.update(
            {
                "ticks": scenario.config.playing_ticks,
                "auction": scenario.config.auction_strategy,
                "revealed": scenario.config.reveal_game_length,
                "teams": teams,
                "budget": budget,
                "population": result.population,
                "stores_total": result.stores_total,
                "rows": [
                    {
                        "team": t.team,
                        "label": label_of[t.team],
                        "rank": t.rank,
                        "score": t.score,
                        "dnq": t.classification is not None,
                        "stores": t.stores,
                        "paid": t.paid_at_auction,
                        "customers": t.customers,
                        "sold": t.units_sold,
                        "wasted": t.units_wasted,
                        "short": t.short_store_ticks,
                        "rejected": t.rejected_actions,
                        "refused": t.refused_bids,
                        "errors": t.agent_errors,
                        "ms": t.decision_ms_total / max(1, t.decisions),
                        "ms_max": t.decision_ms_max,
                    }
                    for t in result.ranking()
                ],
                "error": None,
            }
        )
    except Exception as exc:
        record["error"] = f"{type(exc).__name__}: {exc}\n{traceback.format_exc(limit=8)}"
    record["wall_s"] = round(time.perf_counter() - started, 2)
    return record


def run(args: argparse.Namespace) -> None:
    jobs = plan(args)
    workers = args.workers or os.cpu_count() or 1
    started = time.time()
    records: list[dict[str, Any]] = []
    with ProcessPoolExecutor(max_workers=workers, mp_context=multiprocessing.get_context("spawn")) as pool:
        for k, record in enumerate(pool.map(play, jobs, chunksize=1), 1):
            records.append(record)
            if k % max(1, len(jobs) // 10) == 0 or k == len(jobs):
                print(f"  {k}/{len(jobs)} games, {time.time() - started:.0f} s", file=sys.stderr, flush=True)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"args": vars(args), "records": records}))
    print(render(records))


# --------------------------------------------------------------------------- reporting


def _ci(values: Sequence[float]) -> float:
    return 1.96 * statistics.stdev(values) / math.sqrt(len(values)) if len(values) > 1 else 0.0


def table(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_label: dict[str, list[tuple[dict[str, Any], dict[str, Any]]]] = defaultdict(list)
    for rec in records:
        if rec.get("error"):
            continue
        for row in rec["rows"]:
            by_label[row["label"]].append((row, rec))
    out = []
    for label, rows in by_label.items():
        n = len(rows)
        pct = [(rec["teams"] - row["rank"]) / max(1, rec["teams"] - 1) for row, rec in rows]
        multiple = [row["score"] / rec["budget"] for row, rec in rows]
        out.append(
            {
                "label": label,
                "n": n,
                "rank": statistics.fmean(row["rank"] for row, _ in rows),
                "pct": statistics.fmean(pct),
                "pct_ci": _ci(pct),
                "win": sum(row["rank"] == 1 for row, _ in rows) / n,
                "top3": sum(row["rank"] <= 3 for row, _ in rows) / n,
                "top7": sum(row["rank"] <= FINALISTS for row, _ in rows) / n,
                "dnq": sum(row["dnq"] for row, _ in rows) / n,
                "multiple": statistics.fmean(multiple),
                "paid": statistics.fmean(row["paid"] / rec["budget"] for row, rec in rows),
                "portfolio": statistics.fmean(
                    row["customers"] * rec["teams"] / max(1, rec["population"]) for row, rec in rows
                ),
                "waste": sum(row["wasted"] for row, _ in rows)
                / max(1, sum(row["sold"] + row["wasted"] for row, _ in rows)),
                "errors": sum(row["errors"] for row, _ in rows),
                "rejected": sum(row["rejected"] for row, _ in rows),
                "ms": statistics.fmean(row["ms"] for row, _ in rows),
                "ms_max": max(row["ms_max"] for row, _ in rows),
            }
        )
    out.sort(key=lambda e: -e["pct"])
    return out


def paired(records: list[dict[str, Any]]) -> list[str]:
    games: dict[tuple[str, int], dict[str, dict[str, Any]]] = defaultdict(dict)
    for rec in records:
        if rec.get("error") or rec.get("variant") is None:
            continue
        row = next(r for r in rec["rows"] if r["label"] == rec["variant"])
        games[(rec["family"], rec["index"])][rec["variant"]] = {
            **row,
            "budget": rec["budget"],
            "teams": rec["teams"],
        }
    labels = sorted({v for g in games.values() for v in g})
    if len(labels) < 2:
        return []
    base = labels[0] if "base" not in labels else "base"
    lines = [f"Paired against {base!r} (same games; rank delta < 0 and score delta > 0 favour the variant):"]
    for label in labels:
        if label == base:
            continue
        d_rank, d_mult, better, worse = [], [], 0, 0
        for g in games.values():
            if base in g and label in g:
                a, b = g[base], g[label]
                d_rank.append(b["rank"] - a["rank"])
                d_mult.append((b["score"] - a["score"]) / a["budget"])
                better += (b["rank"], -b["score"]) < (a["rank"], -a["score"])
                worse += (b["rank"], -b["score"]) > (a["rank"], -a["score"])
        if not d_rank:
            continue
        lines.append(
            f"  {label:<24} games {len(d_rank):>4}  rank {statistics.fmean(d_rank):+.2f} ± {_ci(d_rank):.2f}"
            f"  score {statistics.fmean(d_mult):+.3f} ± {_ci(d_mult):.3f} budgets"
            f"  better {better} / worse {worse}"
        )
    return lines


def render(records: list[dict[str, Any]], *, focus: Sequence[str] = ()) -> str:
    ok = [r for r in records if not r.get("error")]
    failed = [r for r in records if r.get("error")]
    lines = [f"{len(ok)} games ({len(failed)} failed)"]
    for r in failed[:3]:
        lines.append(f"  FAILED {r['family']} #{r['index']}: {r['error'].splitlines()[0]}")
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in ok:
        groups[f"{r['family']} {r['auction'][:3].lower()} {r['ticks']}t"].append(r)
    header = f"{'bot':<26}{'n':>5}{'rank':>6}{'pct':>7}{'±':>6}{'win':>6}{'top3':>6}{'top7':>6}{'dnq':>6}{'x':>7}{'paid':>6}{'port':>6}{'waste':>7}{'err':>5}{'rej':>5}{'ms':>6}"
    for title, recs in [("ALL", ok), *sorted(groups.items())]:
        rows = table(recs)
        if title != "ALL" and focus:
            rows = [r for r in rows if r["label"] in focus]
        lines.append(f"\n== {title} ({len(recs)} games)")
        lines.append(header)
        for e in rows:
            lines.append(
                f"{e['label'][:25]:<26}{e['n']:>5}{e['rank']:>6.1f}{e['pct']:>7.3f}{e['pct_ci']:>6.3f}"
                f"{e['win']:>6.2f}{e['top3']:>6.2f}{e['top7']:>6.2f}{e['dnq']:>6.2f}{e['multiple']:>7.2f}"
                f"{e['paid']:>6.2f}{e['portfolio']:>6.2f}{e['waste']:>7.3f}{e['errors']:>5}{e['rejected']:>5}{e['ms']:>6.1f}"
            )
    lines += ["", *paired(ok)]
    return "\n".join(lines)


def report(args: argparse.Namespace) -> None:
    records: list[dict[str, Any]] = []
    for path in args.files:
        records += json.loads(Path(path).read_text())["records"]
    print(render(records, focus=args.focus or ()))


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="arena.opus_lab", description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run")
    r.add_argument("--seat", action="append", default=[])
    r.add_argument("--variant", action="append", default=[])
    r.add_argument("--pool", action="append", default=None)
    r.add_argument("--family", action="append", default=None)
    r.add_argument("--games", type=int, default=30)
    r.add_argument("--series", type=int, default=3)
    r.add_argument("--teams", type=int, default=21)
    r.add_argument("--map", choices=("family", "default"), default="family")
    r.add_argument(
        "--ticks", type=int, action="append", default=None, help="game lengths instead of the family's"
    )
    r.add_argument("--seed", default="opus")
    r.add_argument("--workers", type=int, default=0)
    r.add_argument("--shard", default=None)
    r.add_argument("--out", required=True)
    rep = sub.add_parser("report")
    rep.add_argument("files", nargs="+")
    rep.add_argument("--focus", action="append", default=None, help="labels to show in the per-format tables")
    args = parser.parse_args(argv)
    if args.command == "run":
        args.pool = args.pool or list(DEV_GROUPS)
        args.family = args.family or ["organizers"]
        run(args)
    else:
        report(args)


if __name__ == "__main__":
    main()
