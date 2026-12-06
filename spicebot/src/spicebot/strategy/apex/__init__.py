"""Decision modules of the ``apex_predator`` strategy, one concern per file.

Each module is a mixin over the SpiceBot shop and auction (``EnhancedV3Agent`` and the classes
under it). A module overrides only the decisions it owns, reads its numbers from
``[strategy.apex_predator]`` (keys prefixed with the module's name) and has a switch that turns it
off, in which case the decision is exactly the one of ``enhanced_v3``.

* :mod:`supply`    contracts: which supplier, what offer, how long, when to roll
* :mod:`pricing`   the shelf price: profit now against rating later
* :mod:`auction`   one round at a time (SEQUENTIAL)
* :mod:`parallel`  rounds open together (ZONE_PARALLEL)
"""
