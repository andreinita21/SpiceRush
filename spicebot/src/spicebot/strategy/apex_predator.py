"""`apex_predator`: `enhanced_v3` with its decisions rebuilt module by module.

The base is `enhanced_v3` (the prize auction of `enhanced_v2`, the adaptive strategy's shop, the
supplier premium that rises on evidence). On top of it sit the modules of
:mod:`spicebot.strategy.apex`; each has a switch in ``[strategy.apex_predator]`` and, switched
off, leaves the decision of `enhanced_v3` untouched. With every switch off this strategy plays
exactly like `enhanced_v3`, which is how each module is measured (paired duels, arena/apex_bench.py).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from spicebot.config import parse_section, setting
from spicebot.rules.formulas import FIRST_DELIVERY_AFTER_TICKS
from spicebot.strategy.apex.auction import AuctionMixin
from spicebot.strategy.apex.parallel import ParallelMixin
from spicebot.strategy.apex.pricing import PricingMixin
from spicebot.strategy.apex.supply import SHORTEST_ROLLED_DURATION, SupplyMixin
from spicebot.strategy.enhanced_v3 import EnhancedV3Agent, EnhancedV3Config


@dataclass(frozen=True, slots=True)
class ApexPredatorConfig(EnhancedV3Config):
    # --- supply (keys start with ``supply_``) ---
    supply_learned_premium: bool = setting()
    supply_premium_start: int = setting(ge=0)
    supply_prior_factor: float = setting(ge=0)
    supply_premium_step: int = setting(ge=0)
    supply_premium_max: int = setting(ge=0)
    supply_premium_patience: int = setting(ge=1)
    supply_value_margin: int = setting(ge=0)
    supply_swap_roll: bool = setting()
    supply_swap_premium: int = setting(ge=0)
    supply_swap_min_duration: int = setting(ge=SHORTEST_ROLLED_DURATION)
    supply_queue_wait: bool = setting()
    supply_wait_min_left: int = setting(ge=FIRST_DELIVERY_AFTER_TICKS)
    supply_wait_cash_share: float = setting(ge=0, le=1)
    supply_wait_ticks: int = setting(ge=0)
    supply_growth_duration: bool = setting()
    supply_standing_orders: bool = setting()
    supply_standing_gain: int = setting(ge=1)
    supply_dear_duration: int = setting(ge=SHORTEST_ROLLED_DURATION)
    supply_standing_share: float = setting(ge=0, le=1)
    supply_standing_piece: float = setting(ge=0, le=1)
    supply_standing_duration: int = setting(ge=SHORTEST_ROLLED_DURATION)
    supply_standing_premium: int = setting(ge=0)
    supply_standing_failures: int = setting(ge=1)
    supply_saving_offer: bool = setting()
    supply_prior_miss: float = setting(ge=0, le=1)
    supply_prior_miss_decay: float = setting(ge=0, le=1)
    supply_prior_weight: float = setting(ge=0)
    supply_memory: float = setting(ge=0, le=1)
    supply_prior_hazard: float = setting(gt=0, le=1)
    supply_hazard_wait: bool = setting()
    supply_tier_prior: bool = setting()
    supply_share_factor: float = setting(ge=0)
    supply_split_orders: bool = setting()
    supply_piece_units: int = setting(ge=1)
    supply_max_pieces: int = setting(ge=1)
    supply_split_live_limit: int = setting(ge=0)
    supply_split_budget_share: float = setting(ge=0, le=1)
    supply_fair_split: bool = setting()
    supply_growth_irr: bool = setting()

    # --- pricing (keys start with ``pricing_``) ---
    pricing_exact_reading: bool = setting()
    pricing_reading_memory: float = setting(ge=0, le=1)
    pricing_top_reading: bool = setting()
    pricing_top_step: float = setting(ge=0)
    pricing_plan: bool = setting()
    pricing_cash_guard: bool = setting()
    pricing_plan_steps: int = setting(ge=1)
    pricing_plan_sweeps: int = setting(ge=1)
    pricing_value_weight: float = setting(ge=0)
    pricing_value_memory: float = setting(ge=0, le=1)
    pricing_rival_weight: float = setting(ge=0)
    pricing_field_response: float = setting(ge=0, le=1)
    pricing_response_memory: float = setting(ge=0, le=1)
    pricing_response_doubt: float = setting(gt=0)
    pricing_follow_limit: float = setting(gt=0)
    pricing_max_discount: float = setting(ge=0, le=1)
    pricing_drift_memory: float = setting(ge=0, le=1)
    pricing_defend: bool = setting()
    pricing_defend_weight: float = setting(ge=0)
    pricing_trace: bool = setting()

    # --- auction, one round at a time (keys start with ``auction_``) ---
    auction_lookahead: bool = setting()
    auction_playing_teams: bool = setting()
    auction_first_store_raise: bool = setting()
    auction_worth_cap: bool = setting()
    auction_selection: bool = setting()
    auction_min_evidence: float = setting(ge=0)
    auction_alike_span: float = setting(gt=0)
    auction_memory: float = setting(gt=0)
    auction_price_margin: float = setting(ge=0)
    auction_prior_weight: float = setting(gt=0)
    auction_price_spread: float = setting(ge=0)
    auction_late_share: float = setting(ge=0, le=1)
    auction_late_weight: float = setting(gt=0)
    auction_raise_spread: float = setting(gt=0)
    auction_exposure: float = setting(ge=0, le=1)
    auction_phases: int = setting(ge=1)
    auction_ticks: int = setting(ge=1)
    auction_customer_worth: float = setting(gt=0)
    auction_capital_ticks: float = setting(ge=0)
    auction_capital_worth: float = setting(ge=0)
    auction_no_store_cost: float = setting(ge=0)
    auction_takeover_share: float = setting(ge=0, le=1)
    auction_impatience: float = setting(ge=0, le=1)
    auction_orders: int = setting(ge=1)
    auction_cash_steps: int = setting(ge=2)
    auction_bid_levels: int = setting(ge=2)

    # --- auction, rounds open together (keys start with ``parallel_``) ---
    parallel_plan: bool = setting()
    parallel_spare_stores: float = setting(ge=0)
    parallel_ticks: int = setting(ge=1)
    parallel_memory: int = setting(ge=1)
    parallel_band: float = setting(gt=0)
    parallel_serious: float = setting(ge=0)
    parallel_prior_weight: float = setting(gt=0)
    parallel_prior_price: float = setting(gt=0)
    parallel_prior_mid: float = setting(ge=0)
    parallel_prior_width: float = setting(gt=0)
    parallel_prior_hold: float = setting(ge=0, le=1)
    parallel_spread: float = setting(ge=0, le=1)
    parallel_foresight: float = setting(ge=0, le=1)
    parallel_floor: float = setting(ge=0, le=1)
    parallel_grid: int = setting(ge=2)
    parallel_cash_value: float = setting(ge=0)
    parallel_capital_ticks: float = setting(ge=0)
    parallel_capital_worth: float = setting(ge=0)
    parallel_cash_floor: float = setting(ge=0, le=1)
    parallel_storeless_cost: float = setting(ge=0)
    parallel_jitter: float = setting(ge=0, le=1)

    @classmethod
    def from_strategy(cls, strategy: Mapping[str, Any]) -> ApexPredatorConfig:
        """``[strategy.apex_predator]`` over ``[strategy.enhanced_v3]`` over ``[strategy.enhanced_v2]``
        over ``[strategy.adaptive]`` over ``[strategy.baseline]``."""
        merged = {
            **strategy.get("baseline", {}),
            **strategy.get("adaptive", {}),
            **strategy.get("enhanced_v2", {}),
            **strategy.get("enhanced_v3", {}),
            **strategy.get("apex_predator", {}),
        }
        return parse_section("strategy.apex_predator", cls, merged)


class ApexPredatorAgent(AuctionMixin, ParallelMixin, PricingMixin, SupplyMixin, EnhancedV3Agent):
    name = "apex_predator"

    def __init__(self, cfg: ApexPredatorConfig) -> None:
        super().__init__(cfg)
        self.cfg: ApexPredatorConfig = cfg
