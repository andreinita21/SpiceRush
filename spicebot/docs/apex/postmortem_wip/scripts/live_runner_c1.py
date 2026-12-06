"""One bot process in a live arena match: the real runtime (HTTP + SSE + clock + retries) of
`spicebot run`, with the strategy taken from an arena spec.

    python -m arena.live_runner '{"kind": "opponent", "name": "shark"}'

Server URL and team key come from SPICEBOT_URL / SPICEBOT_API_KEY, exactly as for the real bot.
SpiceBot itself (kind "spicebot") gets the same agent `spicebot run` would build, including the
fallback to the baseline strategy.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import random
import signal
import sys
import time
from pathlib import Path

from arena.core import build_agent
from spicebot.config import load_settings
from spicebot.logging_setup import Journal, configure_logging
from spicebot.runtime.bot import Counters, LiveBot


def main() -> int:
    spec = json.loads(sys.argv[1])
    # The remote launcher (arena/remote.py) runs an arena opponent on a real server through this
    # runner: it asks for a text log, a journal for every kind of bot, and the one-bot-per-key lock.
    overrides: dict[str, dict[str, object]] = {
        "lifecycle": {"forever": os.environ.get("ARENA_FOREVER") == "1"},
        "runtime": {"log_format": os.environ.get("ARENA_LOG_FORMAT", "json"),
                    "log_level": os.environ.get("ARENA_LOG_LEVEL", "INFO")},
    }
    settings = load_settings(os.environ.get("SPICEBOT_PROFILE", "development"), overrides=overrides, require_server=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    redactor = configure_logging(
        settings.runtime.log_level,
        settings.runtime.log_format,
        secrets=settings.secrets(),
        log_file=settings.var_dir / "logs" / f"bot-{stamp}.log",
    )
    keep_journal = spec.get("kind") == "spicebot" or os.environ.get("ARENA_JOURNAL") == "1"
    journal = Journal(settings.var_dir / "journal" / f"{stamp}.jsonl", redactor) if keep_journal else None
    if os.environ.get("ARENA_INSTANCE_LOCK") == "1":
        from spicebot.runtime.instance_lock import AlreadyRunning, InstanceLock

        lock = InstanceLock(settings.server.base_url, settings.server.api_key or "")
        try:
            lock.acquire()
        except AlreadyRunning as exc:
            print(f"{exc}. Two bots on one key steal each other's event stream; stop the other one first.")
            return 2
    agent = build_agent(spec, dict(settings.strategy), random.Random(os.environ.get("SPICEBOT_API_KEY", "")), live=True)
    bot = LiveBot(settings, agent, journal=journal)

    async def run() -> Counters:
        # Stop as `spicebot run` does: after the current step, so the report below is still written.
        # Without this a bot stopped from the launcher (SIGINT) or by the arena (SIGTERM) left no
        # summary.json, and a bot that plays game after game is only ever stopped that way.
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            with contextlib.suppress(NotImplementedError):  # event loops on Windows have no signal handlers
                loop.add_signal_handler(sig, bot.stop)
        return await bot.run()

    counters = asyncio.run(run())
    summary = {"games": counters.results, **bot.report()}
    Path(settings.var_dir).mkdir(parents=True, exist_ok=True)
    (Path(settings.var_dir) / "summary.json").write_text(json.dumps(summary, default=str, indent=1), encoding="utf-8")
    print(json.dumps(summary, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
