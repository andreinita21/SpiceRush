"""Build the configured strategy by name."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from spicebot.config import ConfigError, Settings
from spicebot.core.model import Agent
from spicebot.strategy.adaptive import AdaptiveAgent, AdaptiveConfig
from spicebot.strategy.baseline import BaselineAgent, BaselineConfig

STRATEGIES = ("baseline", "adaptive")


def make_agent_from(strategy: Mapping[str, Any]) -> Agent:
    """Build the agent described by a ``[strategy]`` table (``name`` plus that strategy's own table)."""
    name = strategy.get("name")
    if name == "baseline":
        return BaselineAgent(BaselineConfig.from_strategy(strategy))
    if name == "adaptive":
        return AdaptiveAgent(AdaptiveConfig.from_strategy(strategy))
    raise ConfigError(f"strategy.name: unknown strategy {name!r} (available: {', '.join(STRATEGIES)})")


def make_agent(settings: Settings) -> Agent:
    return make_agent_from(settings.strategy)
