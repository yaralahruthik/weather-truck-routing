"""Address suggestions from Geoapify, limited to the lower 48 states."""

import json
from dataclasses import asdict, dataclass
from typing import Any

import httpx

from truck_routing.features.places.time_zones import (
    EAST,
    NORTH,
    SOUTH,
    WEST,
    is_in_lower_48,
    time_zone_at,
)
from truck_routing.platform.cache import Cache
from truck_routing.platform.outbound import Params, get, json_body
from truck_routing.platform.providers import Failure, ProviderError

SERVICE = "Geoapify"
URL = "https://api.geoapify.com/v1/geocode/autocomplete"

_TIMEOUT_SECONDS = 8
_CACHE_SECONDS = 7 * 24 * 3600
_LIMIT = 6


@dataclass(frozen=True, slots=True)
class Suggestion:
    id: str
    label: str
    lat: float
    lon: float
    time_zone: str


class Geoapify:
    def __init__(self, client: httpx.AsyncClient, key: str, cache: Cache) -> None:
        self._client = client
        self._key = key
        self._cache = cache

    async def suggest(self, text: str) -> list[Suggestion]:
        """Places whose name or address starts like the text, best first."""
        text = " ".join(text.lower().split())
        cache_key = f"places:v1:{text}"
        cached = (await self._cache.get_many([cache_key])).get(cache_key)
        if cached is not None:
            return [Suggestion(**entry) for entry in json.loads(cached)]

        params: Params = {
            "apiKey": self._key,
            "text": text,
            "format": "json",
            "lang": "en",
            "limit": _LIMIT,
            "filter": f"rect:{WEST},{SOUTH},{EAST},{NORTH}|countrycode:us",
        }
        response = await get(self._client, SERVICE, URL, params, _TIMEOUT_SECONDS)
        if response.status_code != 200:
            raise ProviderError(SERVICE, Failure.UNAVAILABLE)
        body = json_body(response, SERVICE)
        try:
            found = [_suggestion(result) for result in body["results"]]
        except KeyError, TypeError, ValueError:
            raise ProviderError(SERVICE, Failure.UNAVAILABLE) from None
        # The same city can come back twice, as a city and as a county or district.
        by_label: dict[str, Suggestion] = {}
        for suggestion in found:
            if is_in_lower_48(suggestion.lat, suggestion.lon):
                by_label.setdefault(suggestion.label, suggestion)
        suggestions = list(by_label.values())
        text = json.dumps([asdict(s) for s in suggestions])
        await self._cache.put(cache_key, text, _CACHE_SECONDS)
        return suggestions


def _suggestion(result: dict[str, Any]) -> Suggestion:
    lat, lon = float(result["lat"]), float(result["lon"])
    if result.get("result_type") == "city" and result.get("city") and result.get("state_code"):
        label = f"{result['city']}, {result['state_code']}"
    else:
        label = result["formatted"].removesuffix(", United States of America")
    return Suggestion(
        id=result["place_id"], label=label, lat=lat, lon=lon, time_zone=time_zone_at(lat, lon)
    )
