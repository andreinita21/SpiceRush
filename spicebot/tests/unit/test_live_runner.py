"""The arena's live runner: an opponent object is not carried from one game into the next."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # the arena package lives beside src/

from arena.live_runner import FreshEachGame


class Remembering:
    """An opponent as the arena's are: it counts what it has done and never forgets."""

    name = "remembering"

    def __init__(self) -> None:
        self.calls = 0
        self.failures = 0

    def auction_bid(self, obs: Any, rnd: Any, *, final: bool) -> int | None:
        self.calls += 1
        return self.calls

    def actions(self, obs: Any) -> list[Any]:
        self.calls += 1
        if obs.tick == 13:
            self.failures += 1  # as FallbackAgent counts a call its primary failed on
        return [self.calls]


def obs(tick: int, closed: int) -> Any:
    return SimpleNamespace(tick=tick, rounds_closed=closed)


def test_an_opponent_starts_every_game_as_a_new_object() -> None:
    built: list[Remembering] = []

    def build() -> Remembering:
        built.append(Remembering())
        return built[-1]

    agent = FreshEachGame(build)  # type: ignore[arg-type]
    assert agent.name == "remembering" and agent.games == 1
    # One game: the auction (rounds close, the tick stays 0), then the ticks.
    assert agent.auction_bid(obs(0, 0), None, final=False) == 1  # type: ignore[arg-type]
    assert agent.auction_bid(obs(0, 1), None, final=True) == 2  # type: ignore[arg-type]
    assert agent.actions(obs(0, 2)) == [3]
    assert [agent.actions(obs(t, 40)) for t in (0, 1, 2, 13)] == [[4], [5], [6], [7]]
    assert len(built) == 1 and agent.failures == 1
    # The next game's auction: the tick counter and the closed rounds are back at zero.
    assert agent.auction_bid(obs(0, 0), None, final=False) == 1  # type: ignore[arg-type]
    assert len(built) == 2 and agent.games == 2
    assert agent.actions(obs(13, 40)) == [2]
    assert agent.failures == 2, "fallbacks are counted over the whole run"
    # A game cancelled during its auction and started again: fewer rounds closed than before.
    agent.actions(obs(0, 3))
    assert len(built) == 3
    agent.auction_bid(obs(0, 1), None, final=False)  # type: ignore[arg-type]
    assert len(built) == 4
