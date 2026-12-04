"""Simulated opponents: distinct strategies used to stress and benchmark our bot.

The concrete strategies live in modules by theme (``bidders``, ``traders``, ``strategists``); each
exports ``OPPONENTS``, a list of :class:`~spicebot.sim.opponents.base.BaseOpponent` subclasses.
They are loaded on demand, so importing the package never drags them all in. A theme module that
is not present is skipped (the set of opponents is a plug-in point); a module that is present but
fails to import is an error, never silently ignored.
"""

from __future__ import annotations

import importlib
import importlib.util

from spicebot.sim.opponents.base import BaseOpponent

GROUPS = ("bidders", "traders", "strategists")


def all_opponents() -> dict[str, type[BaseOpponent]]:
    """Every available opponent class by its ``name``, in a stable order."""
    found: dict[str, type[BaseOpponent]] = {}
    for group in GROUPS:
        module_name = f"{__name__}.{group}"
        if importlib.util.find_spec(module_name) is None:
            continue
        for cls in importlib.import_module(module_name).OPPONENTS:
            if cls.name in found:
                raise ValueError(f"duplicate opponent name {cls.name!r} in {group}")
            found[cls.name] = cls
    return found
