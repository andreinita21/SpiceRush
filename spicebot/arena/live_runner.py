"""One bot process in a live arena match: the real runtime (HTTP + SSE + clock + retries) of
`spicebot run`, with the strategy taken from an arena spec.

    python -m arena.live_runner '{"kind": "opponent", "name": "shark"}'

Server URL and team key come from SPICEBOT_URL / SPICEBOT_API_KEY, exactly as for the real bot.
SpiceBot itself (kind "spicebot") gets the same agent `spicebot run` would build, including the
fallback to the baseline strategy.
"""

from __future__ import annotations

import asyncio
import json
import os
import random
import sys
import time
from pathlib import Path

from arena.core import build_agent
from spicebot.config import load_settings
from spicebot.logging_setup import Journal, configure_logging
from spicebot.runtime.bot import LiveBot


def main() -> int:
    spec = json.loads(sys.argv[1])
    overrides: dict[str, dict[str, object]] = {
        "lifecycle": {"forever": False},
        "runtime": {"log_format": "json", "log_level": os.environ.get("ARENA_LOG_LEVEL", "INFO")},
    }
    settings = load_settings(os.environ.get("SPICEBOT_PROFILE", "development"), overrides=overrides, require_server=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    redactor = configure_logging(
        settings.runtime.log_level,
        settings.runtime.log_format,
        secrets=settings.secrets(),
        log_file=settings.var_dir / "logs" / f"bot-{stamp}.log",
    )
    journal = Journal(settings.var_dir / "journal" / f"{stamp}.jsonl", redactor) if spec.get("kind") == "spicebot" else None
    agent = build_agent(spec, dict(settings.strategy), random.Random(os.environ.get("SPICEBOT_API_KEY", "")), live=True)
    bot = LiveBot(settings, agent, journal=journal)
    counters = asyncio.run(bot.run())
    summary = {"games": counters.results, **bot.report()}
    Path(settings.var_dir).mkdir(parents=True, exist_ok=True)
    (Path(settings.var_dir) / "summary.json").write_text(json.dumps(summary, default=str, indent=1), encoding="utf-8")
    print(json.dumps(summary, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
