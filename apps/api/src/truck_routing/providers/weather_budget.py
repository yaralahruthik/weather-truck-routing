"""A limit on live weather that all visitors share, kept below what Open-Meteo allows.

Simulated Weather never passes through here, so it keeps working when the budget is spent.
"""

import logging
import math
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Protocol

logger = logging.getLogger(__name__)

PLACES_PER_USE = 25
"""The shared rate limit counts uses, so a request for many places counts several times."""
PLACES_PER_DAY = 8_000
"""Open-Meteo allows 10,000. The rest allows for uses that are counted late."""


class Budget(Protocol):
    async def spend(self, places: int) -> bool:
        """Count a request for this many places, and say whether it may go ahead."""
        ...


class Unlimited:
    """For tests and local development."""

    async def spend(self, places: int) -> bool:
        return True


class Limiter(Protocol):
    async def allows(self, action: str, visitor: str) -> bool: ...


class Ledger(Protocol):
    """Remembers how many places were asked for each day."""

    async def used(self, day: str) -> int: ...

    async def add(self, day: str, places: int) -> None: ...


class SharedBudget:
    def __init__(self, limiter: Limiter, ledger: Ledger, now: Callable[[], datetime]) -> None:
        self._limiter = limiter
        self._ledger = ledger
        self._now = now

    async def spend(self, places: int) -> bool:
        day = f"{self._now().astimezone(UTC):%Y%m%d}"
        if await self._ledger.used(day) + places > PLACES_PER_DAY:
            logger.warning("The weather budget for the day is spent")
            return False
        for _ in range(math.ceil(places / PLACES_PER_USE)):
            if not await self._limiter.allows("weather", "everyone"):
                logger.warning("The weather budget for the minute is spent")
                return False
        await self._ledger.add(day, places)
        return True
