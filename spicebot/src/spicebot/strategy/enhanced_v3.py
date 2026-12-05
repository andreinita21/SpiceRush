"""`enhanced_v3`: `enhanced_v2` with a supplier premium that rises on evidence (E41).

Everything is `enhanced_v2` (its auction, the adaptive strategy's shop) except one decision of the
shop: at a contested supplier the offer is list + ``queue_premium`` (1) as before, but once one of
our contracts has stayed in that supplier's queue a tick after it could first have activated, the
offer there rises to list + ``evidence_premium`` (5) for ``evidence_memory`` (50) ticks, still
capped at the next dearer supplier's list price (:meth:`BaselineAgent._premium`).

Why (docs/EXPERIMENTS.md, E41): rivals that pay +2..+7 for capacity and sign 24-50 tick contracts
(the round-2 OpenAI bots, E40) win every queue against list + 1 and leave us the dearest
suppliers: 2.5-4.5 credits more per unit received. A fixed premium of 5 fixes that and wastes money
where nobody contests the queues; the evidence keeps the first and avoids the second.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from spicebot.config import parse_section
from spicebot.strategy.enhanced_v2 import EnhancedV2Agent, EnhancedV2Config


@dataclass(frozen=True, slots=True)
class EnhancedV3Config(EnhancedV2Config):
    @classmethod
    def from_strategy(cls, strategy: Mapping[str, Any]) -> EnhancedV3Config:
        """``[strategy.enhanced_v3]`` over ``[strategy.enhanced_v2]`` over ``[strategy.adaptive]``
        over ``[strategy.baseline]``."""
        merged = {
            **strategy.get("baseline", {}),
            **strategy.get("adaptive", {}),
            **strategy.get("enhanced_v2", {}),
            **strategy.get("enhanced_v3", {}),
        }
        return parse_section("strategy.enhanced_v3", cls, merged)


class EnhancedV3Agent(EnhancedV2Agent):
    name = "enhanced_v3"

    def __init__(self, cfg: EnhancedV3Config) -> None:
        super().__init__(cfg)
        self.cfg: EnhancedV3Config = cfg
