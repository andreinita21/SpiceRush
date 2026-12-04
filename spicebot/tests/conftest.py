"""Shared test helpers. No test here opens a real network connection."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Coroutine, Mapping
from pathlib import Path
from typing import Any

import pytest

from spicebot.config import Settings, load_settings

FIXTURES = Path(__file__).parent / "fixtures"
TEST_KEY = "unit-test-key-0123456789abcdef"
TEST_URL = "http://game.test"


def run(coro: Coroutine[Any, Any, Any]) -> Any:
    return asyncio.run(coro)


def fixture_json(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def make_settings(
    overrides: Mapping[str, Mapping[str, Any]] | None = None,
    *,
    profile: str = "development",
    env: Mapping[str, str] | None = None,
) -> Settings:
    """Settings built from the shipped config files with a fake server and key."""
    base_env = {"SPICEBOT_URL": TEST_URL, "SPICEBOT_API_KEY": TEST_KEY}
    return load_settings(profile, env={**base_env, **(env or {})}, overrides=overrides)


@pytest.fixture
def settings() -> Settings:
    return make_settings()


@pytest.fixture
def sse_events() -> dict[str, Any]:
    return fixture_json("sse_events.json")
