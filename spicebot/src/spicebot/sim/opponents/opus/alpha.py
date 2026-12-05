"""``opus-alpha``: placeholder, being written (see docs/OPUS_BOTS.md)."""

from __future__ import annotations

from spicebot.sim.opponents.base import BaseOpponent


class OpusAlpha(BaseOpponent):
    name = "opus-alpha"
    description = "Placeholder while the bot is being written."
    #: Left out of the whole-game tests until the bot is written.
    placeholder = True
