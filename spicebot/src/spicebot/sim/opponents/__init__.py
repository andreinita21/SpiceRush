"""Simulated opponents: distinct strategies used to stress and benchmark our bot.

The concrete strategies live in modules by theme; each exports ``OPPONENTS``, a list of
:class:`~spicebot.sim.opponents.base.BaseOpponent` subclasses. They are loaded on demand, so
importing the package never drags them all in. A theme module that is not present is skipped (the
set of opponents is a plug-in point); a module that is present but fails to import is an error,
never silently ignored.

Two sets are kept apart on purpose:

  * :data:`GROUPS` are the opponents the strategy was developed and calibrated against;
  * :data:`HELD_OUT_GROUPS` were written separately, without looking at the strategy, and were
    never played while it was developed or tuned. They are used only to evaluate it once it is
    frozen. A strategy change made after looking at results against them turns them into
    development opponents, and a new held-out set is then needed.
"""

from __future__ import annotations

import importlib
import importlib.util
from collections.abc import Sequence

from spicebot.sim.opponents.base import BaseOpponent

GROUPS = ("bidders", "traders", "strategists")
HELD_OUT_GROUPS = ("holdout",)
#: Written for the team's arena after the strategy was frozen; never part of the benchmarks.
#: ``opus`` holds the rivals Claude (Opus) wrote independently of SpiceBot's strategies;
#: ``openai_plans`` plays the plans OpenAI models (ChatGPT, Codex) proposed for this contest;
#: ``observed`` plays what real rival bots did on the teams' practice server (E42, E43);
#: ``realfield`` clones those teams one by one, auction included, from the full match exports;
#: ``hostile`` holds the red team: rivals that play against SpiceBot on purpose (docs/apex/redteam.md).
ARENA_GROUPS = ("challengers", "opus", "openai_plans", "observed", "realfield", "hostile")
ALL_GROUPS = GROUPS + HELD_OUT_GROUPS + ARENA_GROUPS


def all_opponents(groups: Sequence[str] = GROUPS) -> dict[str, type[BaseOpponent]]:
    """Every available opponent class of ``groups`` by its ``name``, in a stable order. The default
    is the development set; pass :data:`ALL_GROUPS` to resolve any opponent by name."""
    unknown = [g for g in groups if g not in ALL_GROUPS]
    if unknown:
        raise ValueError(f"unknown opponent group {', '.join(unknown)} (available: {', '.join(ALL_GROUPS)})")
    found: dict[str, type[BaseOpponent]] = {}
    for group in groups:
        module_name = f"{__name__}.{group}"
        if importlib.util.find_spec(module_name) is None:
            continue
        for cls in importlib.import_module(module_name).OPPONENTS:
            if cls.name in found:
                raise ValueError(f"duplicate opponent name {cls.name!r} in {group}")
            found[cls.name] = cls
    return found
