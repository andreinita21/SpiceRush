"""Command-line entry point.

    spicebot check-config [--profile P]      validate and print the effective configuration
    spicebot smoke [--profile P] [...]       read-only pre-flight check against the server
    spicebot run [--profile P] [--once]      connect and play (Ctrl+C stops cleanly)
    spicebot simulate [--family F] [...]     play one game in the local simulator
    spicebot benchmark [--family F] [...]    simulated tournament against the opponent bots

``simulate`` and ``benchmark`` never open a network connection; they use the ``simulation``
profile unless ``--profile`` says otherwise.

Exit codes: 0 success, 1 a check or a simulated game failed, 2 configuration error,
3 another bot is already running with the same server and key.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections.abc import Mapping, Sequence
from typing import Any

from spicebot.config import PROFILES, ConfigError, Settings, load_settings
from spicebot.logging_setup import configure_logging


def _parse_set(pairs: Sequence[str]) -> dict[str, dict[str, Any]]:
    """Turn ``section.key=value`` arguments into configuration overrides (values parsed as JSON).
    Deeper names address nested tables: ``strategy.adaptive.roll_contracts=false``."""
    out: dict[str, dict[str, Any]] = {}
    for pair in pairs:
        name, sep, raw = pair.partition("=")
        section, *path = name.split(".")
        if not sep or not section or not path or not all(path):
            raise ConfigError(f"--set expects section.key=value, got {pair!r}")
        try:
            value = json.loads(raw)
        except ValueError:
            value = raw
        target = out.setdefault(section, {})
        for part in path[:-1]:
            target = target.setdefault(part, {})
            if not isinstance(target, dict):
                raise ConfigError(f"--set {pair!r}: {part!r} is a value, not a table")
        target[path[-1]] = value
    return out


def _settings(args: argparse.Namespace, *, require_server: bool | None = None) -> Settings:
    return load_settings(
        args.profile,
        config_dir=args.config_dir,
        overrides=_parse_set(args.set or []),
        require_server=require_server,
    )


def _cmd_check_config(args: argparse.Namespace) -> int:
    settings = _settings(args)
    print(json.dumps(settings.describe(), indent=2, ensure_ascii=False, default=str))
    return 0


def _cmd_smoke(args: argparse.Namespace) -> int:
    from spicebot.runtime.health import smoke_check

    settings = _settings(args, require_server=True)
    configure_logging(settings.runtime.log_level, settings.runtime.log_format, secrets=settings.secrets())
    report = asyncio.run(smoke_check(settings, latency_samples=args.samples, check_stream=not args.no_stream))
    print(json.dumps(report, indent=2, ensure_ascii=False, default=str))
    return 0 if report["ok"] else 1


def _cmd_run(args: argparse.Namespace) -> int:
    import contextlib
    import signal
    import time

    from spicebot.logging_setup import Journal
    from spicebot.runtime.bot import LiveBot
    from spicebot.runtime.instance_lock import AlreadyRunning, InstanceLock
    from spicebot.strategy.registry import make_agent

    overrides = _parse_set(args.set or [])
    if args.once:
        overrides.setdefault("lifecycle", {})["forever"] = False
    settings = load_settings(
        args.profile, config_dir=args.config_dir, overrides=overrides, require_server=True
    )
    stamp = time.strftime("%Y%m%d-%H%M%S")
    redactor = configure_logging(
        settings.runtime.log_level,
        settings.runtime.log_format,
        secrets=settings.secrets(),
        log_file=settings.var_dir / "logs" / f"bot-{stamp}.log",
    )
    journal = (
        Journal(settings.var_dir / "journal" / f"{stamp}.jsonl", redactor)
        if settings.runtime.journal
        else None
    )
    agent = make_agent(settings)  # fails here, before connecting, if the strategy section is invalid
    lock = InstanceLock(settings.server.base_url, settings.server.api_key or "")
    if not args.no_instance_lock:
        try:
            lock.acquire()
        except AlreadyRunning as exc:
            print(
                f"{exc}. Two bots on one key steal each other's event stream; stop the other one first "
                "(or pass --no-instance-lock if you are sure it is gone).",
                file=sys.stderr,
            )
            return 3
    bot = LiveBot(settings, agent, journal=journal)

    async def main() -> int:
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            # Event loops on Windows have no signal handlers; Ctrl+C still ends the run there.
            with contextlib.suppress(NotImplementedError):
                loop.add_signal_handler(sig, bot.stop)
        counters = await bot.run()
        print(json.dumps({"games": counters.results, **bot.report()}, ensure_ascii=False, default=str))
        return 0

    try:
        return asyncio.run(main())
    finally:
        lock.release()


# --------------------------------------------------------------------------- simulator


def _sim_settings(args: argparse.Namespace) -> Settings:
    return load_settings(
        args.profile or "simulation",
        config_dir=args.config_dir,
        overrides=_parse_set(args.set or []),
        require_server=False,
    )


def _pick_families(settings: Settings, names: Sequence[str] | None, file: str | None = None) -> list[Any]:
    from spicebot.sim.scenarios import SCENARIO_FILE, load_families

    families = load_families(settings.config_dir, file or SCENARIO_FILE)
    if not names:
        return list(families.values())
    unknown = [n for n in names if n not in families]
    if unknown:
        raise ConfigError(f"unknown scenario family {', '.join(unknown)} (available: {', '.join(families)})")
    return [families[n] for n in names]


def _pick_opponents(groups: Sequence[str] | None) -> tuple[list[str], list[str]]:
    """(groups, sorted opponent names). Without ``groups``: the development set."""
    from spicebot.sim.opponents import GROUPS, all_opponents

    chosen = list(dict.fromkeys(groups)) if groups else list(GROUPS)
    try:
        names = sorted(all_opponents(chosen))
    except ValueError as exc:
        raise ConfigError(str(exc)) from exc
    if not names:
        raise ConfigError(f"no opponent found in group(s) {', '.join(chosen)}")
    return chosen, names


def _parse_variant(text: str, strategy: Mapping[str, Any]) -> tuple[str, dict[str, Any]]:
    """``NAME:key=value,key=value`` -> (NAME, a copy of the strategy table with those keys changed).
    ``name=<strategy>`` selects another strategy; later keys then apply to that strategy."""
    name, sep, body = text.partition(":")
    if not sep or not name or not body:
        raise ConfigError(f"--variant expects NAME:key=value[,key=value...], got {text!r}")
    active = strategy.get("name")
    table = dict(strategy.get(active, {}))
    for pair in body.split(","):
        key, eq, raw = pair.partition("=")
        key = key.strip()
        if not eq or not key:
            raise ConfigError(f"--variant {name}: expected key=value, got {pair!r}")
        try:
            value = json.loads(raw)
        except ValueError:
            value = raw
        if key == "name":  # switch strategy; the keys that follow belong to that strategy's table
            active, table = value, dict(strategy.get(value, {}))
        else:
            table[key] = value
    return name, {**strategy, "name": active, active: table}


#: What determines the numbers of a simulated tournament: the code, the configuration and the
#: scenario files of experiments. Results and documents written by a run are deliberately not here.
_RESULT_INPUTS = ("src", "config", "experiments/scenarios", "pyproject.toml", "uv.lock")


def _git_state(project_dir: Any) -> dict[str, Any]:
    """Commit the results were produced from, if the project is a git checkout, and whether the
    code or configuration differed from that commit (tracked changes and new files alike)."""
    import subprocess

    def git(*argv: str) -> str | None:
        try:
            done = subprocess.run(
                ["git", *argv], cwd=project_dir, capture_output=True, text=True, timeout=10, check=False
            )
        except (OSError, subprocess.SubprocessError):
            return None
        return done.stdout.strip() if done.returncode == 0 else None

    commit = git("rev-parse", "HEAD")
    status = git("status", "--porcelain", "--", *_RESULT_INPUTS)
    return {
        "commit": commit,
        "uncommitted_changes": bool(status) if status is not None else None,
        "checked_paths": list(_RESULT_INPUTS),
    }


def _cmd_simulate(args: argparse.Namespace) -> int:
    import dataclasses

    from spicebot.runtime.state import beliefs_from
    from spicebot.sim.tournament import GameTask, plan_games, play
    from spicebot.strategy.registry import make_agent_from

    settings = _sim_settings(args)
    sim = settings.simulation
    (family,) = _pick_families(settings, [args.family] if args.family else None, args.scenarios)[:1]
    if args.ticks:
        family = dataclasses.replace(family, playing_ticks=(args.ticks,))
    if args.teams:
        family = dataclasses.replace(family, teams=(args.teams, args.teams))
    make_agent_from(settings.strategy)  # configuration errors surface before the game starts
    seed = sim.seed if args.seed is None else args.seed
    _, opponents = _pick_opponents(args.opponents)
    (plan,) = plan_games([family], games=1, series_len=1, seed=seed, sim=sim, opponents=opponents)
    strategy = json.loads(json.dumps(settings.strategy, default=dict))
    record = play(GameTask(plan, "ours", strategy, sim, beliefs_from(settings.overrides, settings.priors)))
    if record.error:
        print(record.error, file=sys.stderr)
        return 1
    if args.json:
        data = dataclasses.asdict(record)
        data.pop("hero_decision_ms")
        print(json.dumps(data, indent=2, ensure_ascii=False))
        return 0
    print(
        f"family {record.family}, seed {seed}: {record.teams} teams, {record.stores_total} stores "
        f"({record.stores_owned} owned), {record.playing_ticks} ticks, {record.auction_strategy} auction, "
        f"game length {'announced' if record.reveal_game_length else 'hidden'}, "
        f"starting budget {record.starting_balance}, simulated in {record.wall_s:.1f} s"
    )
    header = (
        "rank",
        "team",
        "agent",
        "net worth",
        "stores",
        "paid",
        "revenue",
        "sold",
        "wasted",
        "rejected",
        "errors",
        "ms/decision",
    )
    rows = [
        (
            str(t.rank) if t.classified else f"{t.rank} DNQ",
            t.team,
            t.agent,
            str(t.score),
            str(t.stores),
            str(t.paid),
            str(t.revenue),
            str(t.units_sold),
            str(t.units_wasted),
            str(t.rejected_actions),
            str(t.agent_errors),
            f"{t.decision_ms_total / t.decisions:.2f}" if t.decisions else "-",
        )
        for t in record.rows
    ]
    widths = [max(len(header[i]), *(len(r[i]) for r in rows)) for i in range(len(header))]
    for line in (header, *rows):
        print(
            "  ".join(
                cell.ljust(w) if i in (1, 2) else cell.rjust(w)
                for i, (cell, w) in enumerate(zip(line, widths, strict=True))
            )
        )
    return 0


def _cmd_benchmark(args: argparse.Namespace) -> int:
    import dataclasses
    import platform
    import time
    from pathlib import Path

    from spicebot.runtime.state import beliefs_from
    from spicebot.sim.tournament import records_as_json, render, resolve_workers, run_tournament, summarize
    from spicebot.strategy.registry import make_agent_from
    from spicebot.util.procinfo import resource_usage

    settings = _sim_settings(args)
    sim = settings.simulation
    families = _pick_families(settings, args.family, args.scenarios)
    contenders: dict[str, Mapping[str, Any]] = {"current": settings.strategy}
    for text in args.variant or []:
        name, strategy = _parse_variant(text, settings.strategy)
        if name in contenders:
            raise ConfigError(f"--variant {name}: name used twice")
        contenders[name] = strategy
    for name, strategy in contenders.items():
        try:
            make_agent_from(strategy)
        except ConfigError as exc:
            raise ConfigError(f"contender {name}: {exc}") from exc
    games = args.games or sim.games_per_family
    seed = sim.seed if args.seed is None else args.seed
    groups, opponents = _pick_opponents(args.opponents)
    beliefs = beliefs_from(settings.overrides, settings.priors)
    total = games * len(families) * len(contenders)
    workers = resolve_workers(sim.workers if args.workers is None else args.workers, total)
    print(
        f"{total} games: {len(families)} families x {games} games x {len(contenders)} contenders, "
        f"{len(opponents)} opponent kinds, seed {seed}, {workers} workers",
        file=sys.stderr,
    )
    started = time.monotonic()
    step = max(1, total // 20)

    def progress(done: int, count: int) -> None:
        if done % step == 0 or done == count:
            print(f"  {done}/{count} games, {time.monotonic() - started:.0f} s", file=sys.stderr)

    records = run_tournament(
        contenders=contenders,
        families=families,
        games=games,
        seed=seed,
        sim=sim,
        beliefs=beliefs,
        series_len=sim.rounds_per_series,
        opponents=opponents,
        workers=workers,
        progress=progress,
    )
    summary = summarize(records, series_len=sim.rounds_per_series, finalists=sim.finalists)
    text = render(summary)
    print(text)
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        document = {
            "created": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "command": "spicebot benchmark",
            "seed": seed,
            "games_per_family": games,
            "families": [dataclasses.asdict(f) for f in families],
            "contenders": {k: json.loads(json.dumps(v, default=dict)) for k, v in contenders.items()},
            "scenario_file": args.scenarios or "scenarios.toml",
            "opponent_groups": groups,
            "opponents": opponents,
            "simulation": dataclasses.asdict(sim),
            "beliefs": dataclasses.asdict(beliefs),
            "git": _git_state(settings.project_dir),
            "python": platform.python_version(),
            "wall_s": round(time.monotonic() - started, 1),
            "workers": workers,
            # CPU time of all worker processes together and the peak memory of the largest one.
            "process": resource_usage(children=workers > 1),
            "summary": summary,
        }
        if not args.no_games:
            document["games"] = records_as_json(records)
        out.write_text(json.dumps(document, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        out.with_suffix(".md").write_text(text + "\n", encoding="utf-8")
        print(f"written: {out} and {out.with_suffix('.md')}", file=sys.stderr)
    return 1 if summary["games_failed"] else 0


def _add_field_options(p: argparse.ArgumentParser) -> None:
    from spicebot.sim.opponents import ALL_GROUPS

    p.add_argument(
        "--scenarios",
        metavar="FILE",
        help="scenario file: a name inside the config directory or a path (default: scenarios.toml)",
    )
    p.add_argument(
        "--opponents",
        action="append",
        choices=ALL_GROUPS,
        metavar="GROUP",
        help=f"opponent group to draw the field from; repeatable ({', '.join(ALL_GROUPS)}; "
        "default: the development groups, that is all but holdout)",
    )


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--profile", choices=PROFILES, help="configuration profile (default: SPICEBOT_PROFILE)"
    )
    common.add_argument(
        "--config-dir", help="directory holding defaults.toml and profiles/ (default: <project>/config)"
    )
    common.add_argument(
        "--set", action="append", metavar="SECTION.KEY=VALUE", help="override one setting; repeatable"
    )

    parser = argparse.ArgumentParser(prog="spicebot", description=(__doc__ or "").split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser(
        "check-config", parents=[common], help="validate and print the effective configuration"
    )
    p.set_defaults(func=_cmd_check_config)

    p = sub.add_parser("smoke", parents=[common], help="read-only pre-flight check against the server")
    p.add_argument(
        "--samples", type=int, default=10, help="extra GET /game/state calls used to measure latency"
    )
    p.add_argument(
        "--no-stream",
        action="store_true",
        help="skip the event-stream check (required while the bot is connected with the same key)",
    )
    p.set_defaults(func=_cmd_smoke)

    p = sub.add_parser("run", parents=[common], help="connect to the server and play")
    p.add_argument(
        "--once",
        action="store_true",
        help="exit after one finished game instead of waiting for the next lobby",
    )
    p.add_argument(
        "--no-instance-lock",
        action="store_true",
        help="start even if another bot seems to be running with the same server and key",
    )
    p.set_defaults(func=_cmd_run)

    p = sub.add_parser("simulate", parents=[common], help="play one game in the local simulator")
    p.add_argument("--family", help="scenario family from config/scenarios.toml (default: the first one)")
    p.add_argument("--seed", type=int, help="game seed (default: simulation.seed)")
    p.add_argument("--ticks", type=int, help="game length, instead of drawing one from the family")
    p.add_argument("--teams", type=int, help="number of teams, instead of the family's")
    p.add_argument("--json", action="store_true", help="print the full result as JSON")
    _add_field_options(p)
    p.set_defaults(func=_cmd_simulate)

    p = sub.add_parser("benchmark", parents=[common], help="simulated tournament against the opponent bots")
    p.add_argument(
        "--family", action="append", help="scenario family to play; repeatable (default: all of them)"
    )
    p.add_argument("--games", type=int, help="games per family (default: simulation.games_per_family)")
    p.add_argument("--seed", type=int, help="master seed (default: simulation.seed)")
    p.add_argument("--workers", type=int, help="worker processes; 0 = one per CPU core")
    p.add_argument(
        "--variant",
        action="append",
        metavar="NAME:KEY=VALUE[,KEY=VALUE...]",
        help="also play a variant of the configured strategy on the same games; repeatable",
    )
    _add_field_options(p)
    p.add_argument(
        "--out", help="write the full results to this JSON file (and the tables next to it as .md)"
    )
    p.add_argument(
        "--no-games",
        action="store_true",
        help="with --out: keep the configuration and the summary, leave out the per-game rows",
    )
    p.set_defaults(func=_cmd_benchmark)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.func(args))
    except ConfigError as exc:
        print(f"configuration error: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
