"""What the API needs from wherever it runs. `entry.py` supplies Cloudflare's versions."""

import os
import secrets
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Protocol

import httpx

from truck_routing.platform.cache import Cache, MemoryCache
from truck_routing.platform.outbound import new_client
from truck_routing.platform.weather_budget import Budget, Unlimited


class RateLimiter(Protocol):
    async def allows(self, action: str, visitor: str) -> bool:
        """Count one use of the action, and say whether the visitor is within the limit."""
        ...


class NoLimits:
    async def allows(self, action: str, visitor: str) -> bool:
        return True


@dataclass(frozen=True, slots=True)
class Services:
    tomtom_key: str | None
    geoapify_key: str | None
    signing_key: bytes = field(default_factory=lambda: secrets.token_bytes(32))
    """Must be the same wherever requests of one visitor may arrive."""
    cache: Cache = field(default_factory=MemoryCache)
    limiter: RateLimiter = field(default_factory=NoLimits)
    weather_budget: Budget = field(default_factory=Unlimited)
    new_client: Callable[[], httpx.AsyncClient] = new_client
    now: Callable[[], datetime] = lambda: datetime.now(UTC)


_services: Services | None = None


def use(services: Services) -> None:
    global _services
    _services = services


def use_once(make: Callable[[], Services]) -> None:
    """Like `use`, but only makes the services if there are none yet."""
    if _services is None:
        use(make())


def current() -> Services:
    """Outside Cloudflare, keys come from environment variables and nothing is limited."""
    global _services
    if _services is None:
        _services = Services(
            tomtom_key=os.environ.get("TOMTOM_API_KEY"),
            geoapify_key=os.environ.get("GEOAPIFY_API_KEY"),
        )
    return _services
