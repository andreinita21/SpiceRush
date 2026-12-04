"""Command-line entry point.

    spicebot check-config [--profile P]      validate and print the effective configuration
    spicebot smoke [--profile P] [...]       read-only pre-flight check against the server

Exit codes: 0 success, 1 a check failed, 2 configuration error.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections.abc import Sequence
from typing import Any

from spicebot.config import PROFILES, ConfigError, Settings, load_settings
from spicebot.logging_setup import configure_logging


def _parse_set(pairs: Sequence[str]) -> dict[str, dict[str, Any]]:
    """Turn ``section.key=value`` arguments into configuration overrides (values parsed as JSON)."""
    out: dict[str, dict[str, Any]] = {}
    for pair in pairs:
        name, sep, raw = pair.partition("=")
        section, dot, key = name.partition(".")
        if not sep or not dot or not section or not key:
            raise ConfigError(f"--set expects section.key=value, got {pair!r}")
        try:
            value = json.loads(raw)
        except ValueError:
            value = raw
        out.setdefault(section, {})[key] = value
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
