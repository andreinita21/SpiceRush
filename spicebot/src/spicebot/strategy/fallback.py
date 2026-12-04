"""A strategy that cannot take the bot down.

The primary strategy decides. If it raises, the decision of that call is taken by a simpler
strategy instead, the failure is logged with its traceback, and the next call goes to the primary
again. Doing nothing for a tick is safe (prices persist, contracts keep delivering) but it is not
free: a missed bid can cost a store, so a working answer from the fallback is better.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence

from spicebot.core.model import Action, Agent, Observation, RoundInfo
from spicebot.logging_setup import event

log = logging.getLogger("spicebot.strategy")


class FallbackAgent:
    def __init__(self, primary: Agent, fallback: Agent) -> None:
        self.primary = primary
        self.fallback = fallback
        self.name = primary.name
        #: Calls in which the primary strategy failed and the fallback answered.
        self.failures = 0

    def _failed(self, call: str, exc: Exception) -> None:
        self.failures += 1
        event(
            log,
            logging.ERROR,
            "strategy_failed_using_fallback",
            strategy=self.primary.name,
            fallback=self.fallback.name,
            call=call,
            error=f"{type(exc).__name__}: {exc}",
            failures=self.failures,
        )
        log.debug("strategy failure traceback", exc_info=exc)

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        try:
            return self.primary.auction_bid(obs, rnd, final=final)
        except Exception as exc:
            self._failed("auction_bid", exc)
            return self.fallback.auction_bid(obs, rnd, final=final)

    def actions(self, obs: Observation) -> Sequence[Action]:
        try:
            return self.primary.actions(obs)
        except Exception as exc:
            self._failed("actions", exc)
            return self.fallback.actions(obs)
