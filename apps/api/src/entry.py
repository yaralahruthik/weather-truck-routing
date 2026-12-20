"""Where Cloudflare starts. Only this file knows about Cloudflare."""

import os

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "truck_routing.platform.settings")

import logging
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from pyodide.ffi import to_js
from workers import WorkerEntrypoint, asgi, env, wait_until

# Load everything now, so that the first request does not have to.
import truck_routing.urls  # noqa: F401
from truck_routing.platform import services
from truck_routing.platform.asgi import application
from truck_routing.platform.weather_budget import PLACES_PER_DAY, SharedBudget

logger = logging.getLogger(__name__)

_KEYS_PER_READ = 100


# Answers from bindings arrive as Python values: a JavaScript Map or object is already a dict.


class KvCache:
    def __init__(self, namespace: Any) -> None:
        self._namespace = namespace

    async def get_many(self, keys: Sequence[str]) -> dict[str, str]:
        found: dict[str, str] = {}
        try:
            for i in range(0, len(keys), _KEYS_PER_READ):
                entries = await self._namespace.get(to_js(keys[i : i + _KEYS_PER_READ]), "text")
                found |= {key: value for key, value in entries.items() if value}
        except Exception:
            logger.warning("Reading the cache failed", exc_info=True)
        return found

    async def put(self, key: str, value: str, seconds_to_live: int) -> None:
        """Finishes after the response is sent."""
        options = _object(expirationTtl=seconds_to_live)
        try:
            wait_until(self._namespace.put(key, value, options))
        except Exception:
            logger.warning("Writing the cache failed", exc_info=True)


class KvLedger:
    """One entry per use, because adding to a shared number would lose uses that overlap.

    KV can take a minute to show a new entry everywhere, so a burst may go a little over.
    """

    def __init__(self, namespace: Any) -> None:
        self._namespace = namespace

    async def used(self, day: str) -> int:
        try:
            page = await self._namespace.list(_object(prefix=f"weather-used:{day}:"))
            if not page["list_complete"]:
                return PLACES_PER_DAY
            return sum(int(entry["metadata"]) for entry in page["keys"])
        except Exception:
            logger.warning("Reading the weather budget failed", exc_info=True)
            return 0  # The limit per minute still holds.

    async def add(self, day: str, places: int) -> None:
        options = _object(expirationTtl=2 * 86_400, metadata=places)
        try:
            wait_until(self._namespace.put(f"weather-used:{day}:{uuid.uuid4()}", "", options))
        except Exception:
            logger.warning("Writing the weather budget failed", exc_info=True)


class CloudflareLimiter:
    """Each action has its own rate limit binding. Counts are per Cloudflare location."""

    def __init__(self, bindings: dict[str, Any]) -> None:
        self._bindings = bindings

    async def allows(self, action: str, visitor: str) -> bool:
        result = await self._bindings[action].limit(_object(key=visitor))
        return bool(result.success)


def _object(**values: Any) -> Any:
    from js import Object

    return to_js(values, dict_converter=Object.fromEntries)


def _cloudflare_services() -> services.Services:
    limiter = CloudflareLimiter(
        {
            "plan": env.PLAN_LIMIT,
            "corridor": env.CORRIDOR_LIMIT,
            "places": env.PLACES_LIMIT,
            "weather": env.WEATHER_LIMIT,
        }
    )
    return services.Services(
        tomtom_key=getattr(env, "TOMTOM_API_KEY", None),
        geoapify_key=getattr(env, "GEOAPIFY_API_KEY", None),
        cache=KvCache(env.CACHE),
        signing_key=env.CORRIDOR_SIGNING_KEY.encode(),
        limiter=limiter,
        weather_budget=SharedBudget(limiter, KvLedger(env.CACHE), lambda: datetime.now(UTC)),
    )


class Default(WorkerEntrypoint):
    async def fetch(self, request: Any) -> Any:
        services.use_once(_cloudflare_services)
        return await asgi.fetch(application, request, self.env, self.ctx)
