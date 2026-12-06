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
import logging
import os
import random
import signal
import sys
import time
from collections.abc import Callable, Sequence
from pathlib import Path

from arena.core import build_agent
from spicebot.config import load_settings
from spicebot.core.model import Action, Agent, Observation, RoundInfo
from spicebot.logging_setup import Journal, configure_logging, event
from spicebot.runtime.bot import Counters, LiveBot

log = logging.getLogger("spicebot.arena")  # the bot's log is configured on the "spicebot" logger


class FreshEachGame:
    """An arena opponent that is built again for every game.

    The opponents are written for the simulator, which builds every agent anew for each game, and
    they keep what a game taught them in the object: the contracts signed so far, the supplier
    queues they are waiting in, their estimate of the prices around each store, the closing prices
    of the auction. None of them clears it. The live bot keeps its strategy object for the life of
    the process and plays every game it sees with it (``lifecycle.forever``, which the remote
    launcher turns on), so from its second game on an opponent started with the memory of the game
    before: `gpt62_apex_v2` signed 24-tick contracts with its first cash instead of its 4-tick
    start-up contracts, and after about a dozen games the plumbing's own allowance of 4,000
    contracts, counted over all of them, stopped every order. SpiceBot's strategies forget by
    themselves when the tick counter goes back; here the same sign replaces the object.

    A new game is one whose tick counter or number of closed auction rounds is lower than at the
    last call: within a game the runtime never shows a strategy either going back.
    """

    def __init__(self, build: Callable[[], Agent]) -> None:
        self._build = build
        self._agent = build()
        self.name = self._agent.name
        self.games = 1
        self._carried = 0  # calls answered by the fallback in the objects already replaced
        self._tick = self._closed = -1

    @property
    def failures(self) -> int:
        return self._carried + int(getattr(self._agent, "failures", 0))

    def _current(self, obs: Observation) -> Agent:
        if obs.tick < self._tick or obs.rounds_closed < self._closed:
            self._carried += int(getattr(self._agent, "failures", 0))
            self._agent = self._build()
            self.games += 1
            event(log, logging.INFO, "opponent_rebuilt", game=self.games, tick=obs.tick, rounds_closed=obs.rounds_closed)
        self._tick, self._closed = obs.tick, obs.rounds_closed
        return self._agent

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        return self._current(obs).auction_bid(obs, rnd, final=final)

    def actions(self, obs: Observation) -> Sequence[Action]:
        return self._current(obs).actions(obs)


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
    # ARENA_RNG_SEED (set by apex_live --pair-seed) makes a seat's random choices the same in two
    # matches; otherwise they follow the API key, which the server issues anew for every match.
    rng = random.Random(os.environ.get("ARENA_RNG_SEED") or os.environ.get("SPICEBOT_API_KEY", ""))

    def build() -> Agent:
        return build_agent(spec, dict(settings.strategy), rng, live=True)

    # ARENA_KEEP_AGENT=1 plays every game with the first object, as before (to measure what that does).
    keep = spec.get("kind") != "opponent" or os.environ.get("ARENA_KEEP_AGENT") == "1"
    agent = build() if keep else FreshEachGame(build)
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
