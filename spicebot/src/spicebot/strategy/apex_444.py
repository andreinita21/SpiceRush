"""`apex_444`: the auction of `4:44_comeback` and the shop of `apex_predator`, each as it is.

Two strategies of this repository met in one real match (practice server, 6 December 2026, 19
teams; E50 in docs/EXPERIMENTS.md) and each was the better one at a different half of the game:

* the shop of `apex_predator` earned about 5,000 credits per customer, the most of the whole
  field; the shop of `4:44_comeback` 4,100 to 4,400 (it paid two credits over list price for most
  of its goods, `apex_predator` bought most of its own at list price);
* replayed alone in the auctions of that day, `4:44_comeback` bought as many customers or more
  for half the money that the bid of `enhanced_v3` (which `apex_predator` uses) paid.

So this strategy is nothing new: it holds one agent of each kind and lets each decide its half.
Bids for one round at a time come from `4:44_comeback`; prices, contracts and cancellations from
`apex_predator`. Every setting stays in the table of the strategy that owns it
(``[strategy."4:44_comeback"]``, ``[strategy.apex_predator]`` and the tables under them), so a
change measured for one of them is a change here too.

Both agents are asked for every bid, although one answer is used: each then holds what it would
hold in a game of its own (the rounds seen, what was in view at the last look). Rounds open
together (the zone-parallel auction) go to the strategy named by ``parallel``. With
``playing_teams`` the auction agent is told how many teams the standings list when the lobby
held more, as `apex_predator` tells itself.

A bid on which the agent whose turn it is fails is taken from the other one; if both fail, and
for a failure in the shop, the error goes on to the caller (the live bot answers it with the
baseline, see fallback.py).
"""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from spicebot.config import parse_section, setting
from spicebot.core.model import Action, Agent, Observation, RoundInfo
from spicebot.logging_setup import event
from spicebot.strategy.apex.auction import AuctionMixin
from spicebot.strategy.apex_predator import ApexPredatorAgent, ApexPredatorConfig
from spicebot.strategy.enhanced_v4 import EnhancedV4Agent, EnhancedV4Config

log = logging.getLogger("spicebot.strategy")

NAME = "apex_444"
#: Who bids when several rounds are open at once.
PARALLEL_COMEBACK = "4:44_comeback"
PARALLEL_APEX = "apex_predator"


@dataclass(frozen=True, slots=True)
class Apex444Config:
    parallel: str = setting(choices=(PARALLEL_COMEBACK, PARALLEL_APEX))
    playing_teams: bool = setting()

    @classmethod
    def from_strategy(cls, strategy: Mapping[str, Any]) -> Apex444Config:
        return parse_section(f"strategy.{NAME}", cls, strategy.get(NAME, {}))


class Apex444Agent:
    name = NAME

    def __init__(self, cfg: Apex444Config, auction: Agent, shop: Agent) -> None:
        self.cfg = cfg
        self.auction = auction
        self.shop = shop
        #: Decisions that the agent whose turn it was failed on, answered by the other one.
        self.handovers = 0

    @classmethod
    def from_strategy(cls, strategy: Mapping[str, Any]) -> Apex444Agent:
        return cls(
            Apex444Config.from_strategy(strategy),
            EnhancedV4Agent(EnhancedV4Config.from_strategy(strategy)),
            ApexPredatorAgent(ApexPredatorConfig.from_strategy(strategy)),
        )

    @property
    def last_plan(self) -> Any:
        """What the auction agent held at its last bid (the replay tools print it)."""
        return getattr(self.auction, "last_plan", None)

    def _seen_by(self, agent: Agent, obs: Observation) -> Observation:
        """The observation as ``agent`` gets it. The auction agent counts the teams the standings
        list when the lobby held more (`apex_predator` does that for itself): teams that sit in
        the lobby and do not play looked like rivals with free slots and all their cash, which
        on the recorded auctions costs `4:44_comeback` 3.6% of what it buys (E50)."""
        if agent is self.auction and self.cfg.playing_teams:
            return AuctionMixin._auction_teams(obs)
        return obs

    def _handed_over(self, call: str, failed: Agent, exc: Exception) -> None:
        self.handovers += 1
        event(
            log,
            logging.ERROR,
            "apex_444_handover",
            call=call,
            failed=failed.name,
            error=f"{type(exc).__name__}: {exc}",
            handovers=self.handovers,
        )
        log.debug("apex_444 handover traceback", exc_info=exc)

    def auction_bid(self, obs: Observation, rnd: RoundInfo, *, final: bool) -> int | None:
        together = len(obs.open_rounds) > 1
        first, second = (
            (self.shop, self.auction)
            if together and self.cfg.parallel == PARALLEL_APEX
            else (self.auction, self.shop)
        )
        # The agent that does not decide is asked all the same, so that it has seen this round.
        try:
            other: int | None = second.auction_bid(self._seen_by(second, obs), rnd, final=final)
            other_failed: Exception | None = None
        except Exception as exc:  # its answer was not needed: its failure costs nothing yet
            other, other_failed = None, exc
        try:
            return first.auction_bid(self._seen_by(first, obs), rnd, final=final)
        except Exception as exc:
            if other_failed is not None:
                raise
            self._handed_over("auction_bid", first, exc)
            return other

    def actions(self, obs: Observation) -> Sequence[Action]:
        # No handover here: the other agent has not followed the shop (its contracts, what it
        # has learned of the suppliers' queues), so a failure goes to the caller as it is.
        return self.shop.actions(obs)
