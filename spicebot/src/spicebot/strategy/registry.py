"""Build the configured strategy by name.

:func:`make_agent_from` returns the bare strategy (the simulator wants to see its errors);
:func:`make_agent` is what the live bot uses."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from spicebot.config import ConfigError, Settings
from spicebot.core.model import Agent
from spicebot.strategy.adaptive import AdaptiveAgent, AdaptiveConfig
from spicebot.strategy.apex_444 import Apex444Agent
from spicebot.strategy.apex_predator import ApexPredatorAgent, ApexPredatorConfig
from spicebot.strategy.baseline import BaselineAgent, BaselineConfig
from spicebot.strategy.enhanced import EnhancedAgent, EnhancedConfig
from spicebot.strategy.enhanced_v2 import EnhancedV2Agent, EnhancedV2Config
from spicebot.strategy.enhanced_v3 import EnhancedV3Agent, EnhancedV3Config
from spicebot.strategy.enhanced_v4 import EnhancedV4Agent, EnhancedV4Config
from spicebot.strategy.fallback import FallbackAgent
from spicebot.strategy.gemini_carbon import GeminiCarbonAgent, GeminiCarbonConfig

STRATEGIES = (
    "baseline",
    "adaptive",
    "enhanced",
    "enhanced_v2",
    "enhanced_v3",
    "4:44_comeback",
    "enhanced_v4",
    "apex_predator",
    "apex_444",
    "gemini-carbon",
    "gemini_carbon",
)


def make_agent_from(strategy: Mapping[str, Any]) -> Agent:
    """Build the agent described by a ``[strategy]`` table (``name`` plus that strategy's own table)."""
    unknown = sorted(set(strategy) - {"name", *STRATEGIES})
    if unknown:
        # A misplaced or misspelt key must not be ignored: the operator believes it took effect.
        raise ConfigError(
            f"[strategy] unknown key(s): {', '.join(unknown)} (expected name or a table of {', '.join(STRATEGIES)})"
        )
    name = strategy.get("name")
    if name == "baseline":
        return BaselineAgent(BaselineConfig.from_strategy(strategy))
    if name == "enhanced":
        return EnhancedAgent(EnhancedConfig.from_strategy(strategy))
    if name == "adaptive":
        return AdaptiveAgent(AdaptiveConfig.from_strategy(strategy))
    if name == "enhanced_v2":
        return EnhancedV2Agent(EnhancedV2Config.from_strategy(strategy))
    if name == "enhanced_v3":
        return EnhancedV3Agent(EnhancedV3Config.from_strategy(strategy))
    if name == "apex_predator":
        return ApexPredatorAgent(ApexPredatorConfig.from_strategy(strategy))
    if name in ("4:44_comeback", "enhanced_v4"):  # one strategy, its name and its first name
        return EnhancedV4Agent(EnhancedV4Config.from_strategy(strategy))
    if name == "apex_444":  # the auction of 4:44_comeback, the shop of apex_predator
        return Apex444Agent.from_strategy(strategy)
    if name in ("gemini-carbon", "gemini_carbon"):
        return GeminiCarbonAgent(GeminiCarbonConfig.from_strategy(strategy))
    raise ConfigError(f"strategy.name: unknown strategy {name!r} (available: {', '.join(STRATEGIES)})")


def make_agent(settings: Settings) -> Agent:
    """The configured strategy for live play. Anything other than the baseline is wrapped so that
    a failure inside it is answered by the baseline instead of by silence."""
    agent = make_agent_from(settings.strategy)
    if isinstance(agent, BaselineAgent) and type(agent) is BaselineAgent:
        return agent
    return FallbackAgent(agent, BaselineAgent(BaselineConfig.from_strategy(settings.strategy)))
