"""Injectable time source so that timing logic can be tested without real waiting."""

from __future__ import annotations

import asyncio
import time
from typing import Protocol


class Clock(Protocol):
    def monotonic(self) -> float:
        """Seconds from an arbitrary origin; never goes backwards. Use for intervals and deadlines."""

    def wall_ms(self) -> float:
        """Milliseconds since the Unix epoch on the local clock. Use only to relate to server timestamps."""

    async def sleep(self, seconds: float) -> None: ...


class SystemClock:
    def monotonic(self) -> float:
        return time.monotonic()

    def wall_ms(self) -> float:
        return time.time() * 1000.0

    async def sleep(self, seconds: float) -> None:
        if seconds > 0:
            await asyncio.sleep(seconds)
        else:
            await asyncio.sleep(0)


class FakeClock:
    """Deterministic clock for tests: ``sleep`` advances time instantly."""

    def __init__(self, start: float = 1_000.0, wall_ms: float = 1_800_000_000_000.0) -> None:
        self._mono = start
        self._wall_offset_ms = wall_ms - start * 1000.0
        self.slept: list[float] = []

    def monotonic(self) -> float:
        return self._mono

    def wall_ms(self) -> float:
        return self._mono * 1000.0 + self._wall_offset_ms

    def advance(self, seconds: float) -> None:
        self._mono += seconds

    async def sleep(self, seconds: float) -> None:
        self.slept.append(max(0.0, seconds))
        self._mono += max(0.0, seconds)
        await asyncio.sleep(0)


SYSTEM_CLOCK = SystemClock()
