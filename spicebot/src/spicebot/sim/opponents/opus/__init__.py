"""Opus opponents: rivals written by Claude (Opus 5.5) for the arena, each with its own approach.

They are built from the organizers' rules and the :class:`~spicebot.core.model.Observation` alone:
nothing here imports or copies SpiceBot's strategies (``spicebot.strategy`` adaptive, enhanced,
enhanced_v2). They are neither tuned to lose to SpiceBot nor to beat it.

* ``opus-apex``: the first draft, played as proposed (``apex.py``).
* ``opus-panther``: the independent economic player, made as strong as it could be (``panther.py``).
* ``opus-geno``: the board-game strategist, Monopoly colour sets and Catan pips (``geno.py``).
* ``opus-alpha``: the planner, simulating the rest of the auction and the rating war (``alpha.py``).
* ``opus-beta``: the Bayesian, a belief about every rival updated from what it does (``beta.py``).
* ``opus-gamma``: the game theorist, equilibrium bidding and repeated-game pricing (``gamma.py``).

Shared measurement tools (the game's formulas applied to an observation) are in ``kit.py``.
"""

from spicebot.sim.opponents.opus.alpha import OpusAlpha
from spicebot.sim.opponents.opus.apex import OpusApex
from spicebot.sim.opponents.opus.beta import OpusBeta
from spicebot.sim.opponents.opus.gamma import OpusGamma
from spicebot.sim.opponents.opus.geno import OpusGeno
from spicebot.sim.opponents.opus.panther import OpusPanther

OPPONENTS = [OpusApex, OpusPanther, OpusGeno, OpusAlpha, OpusBeta, OpusGamma]
