"""Build the configured strategy by name."""

from __future__ import annotations

from spicebot.config import ConfigError, Settings
from spicebot.core.model import Agent
from spicebot.strategy.baseline import BaselineAgent, BaselineConfig

STRATEGIES = ("baseline",)


def make_agent(settings: Settings) -> Agent:
    name = settings.strategy.get("name")
    if name == "baseline":
        return BaselineAgent(BaselineConfig.from_strategy(settings.strategy))
    raise ConfigError(f"strategy.name: unknown strategy {name!r} (available: {', '.join(STRATEGIES)})")
