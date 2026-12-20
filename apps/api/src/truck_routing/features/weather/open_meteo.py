"""Hourly forecasts from Open-Meteo.

Open-Meteo counts every place as one call: 600 a minute, 5,000 an hour and 10,000 a day.
"""

import asyncio
import json
import math
from array import array
from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx

from truck_routing.features.risk.domain import Weather
from truck_routing.features.weather.sampling import GridPlace
from truck_routing.platform.cache import Cache
from truck_routing.platform.outbound import get, json_body
from truck_routing.platform.providers import Failure, ProviderError
from truck_routing.platform.weather_budget import Budget

SERVICE = "Open-Meteo"
URL = "https://api.open-meteo.com/v1/forecast"

FORECAST_DAYS = 16
WINDOW_DAYS = 4
"""Days fetched from the departure's UTC day."""
MAX_TRIP = timedelta(hours=71)
"""Fits the window for any departure time, with the hour that starts on arrival to spare."""

_HOURS = WINDOW_DAYS * 24
_PLACES_PER_REQUEST = 100
_REQUESTS_AT_ONCE = 3
_TIMEOUT_SECONDS = 15
_CACHE_SECONDS = 3600
_TILE_TENTHS = 40

_VARIABLES = {
    "wind_speed_10m": "mp/h",
    "wind_gusts_10m": "mp/h",
    "rain": "inch",
    "showers": "inch",
    "snowfall": "inch",
}
_MISSING = -1
_WIND_SCALE, _WATER_SCALE = 10, 1000


class PlaceForecast:
    """Hourly weather at one place, kept as small integers to save memory."""

    __slots__ = ("_start", "gust", "rain", "snow", "wind")

    def __init__(self, start: datetime, values: Sequence[Iterable[int]]) -> None:
        self._start = start
        self.wind, self.gust, self.rain, self.snow = (array("h", v) for v in values)

    def at(self, when: datetime) -> Weather | None:
        """The weather at a moment, or None if any reading but the gust is missing.

        Wind is a reading on the hour, so it is interpolated between the hours either side.
        Rain, snow and gusts describe the hour that ends at their time stamp. They come from the
        hour that contains the moment, or that starts at it.
        """
        hours = (when - self._start).total_seconds() / 3600
        before = math.floor(hours)
        after = before + 1
        if before < 0 or after >= len(self.wind):
            return None
        wind_before, wind_after = self.wind[before], self.wind[after]
        rain, snow, gust = self.rain[after], self.snow[after], self.gust[after]
        if _MISSING in (wind_before, wind_after, rain, snow):
            return None
        wind = wind_before + (wind_after - wind_before) * (hours - before)
        return Weather(
            wind_mph=wind / _WIND_SCALE,
            rain_in_per_hr=rain / _WATER_SCALE,
            snow_in_per_hr=snow / _WATER_SCALE,
            gust_mph=None if gust == _MISSING else gust / _WIND_SCALE,
        )

    def to_lists(self) -> list[list[int]]:
        return [v.tolist() for v in (self.wind, self.gust, self.rain, self.snow)]


class OpenMeteo:
    def __init__(
        self,
        client: httpx.AsyncClient,
        cache: Cache,
        now: Callable[[], datetime],
        budget: Budget,
    ) -> None:
        self._client = client
        self._cache = cache
        self._now = now
        self._budget = budget

    async def forecasts(
        self, places: Iterable[GridPlace], departure: datetime
    ) -> dict[GridPlace, PlaceForecast]:
        """Forecasts from the departure's UTC day.

        A place is left out if its request failed or the shared budget is spent.
        """
        start = departure.astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
        # Entries are grouped in tiles, because one cache read can fetch many places at once.
        # The hour in the key makes every place in a tile expire together.
        prefix = f"weather:v1:{start:%Y%m%d}:{int(self._now().timestamp()) // _CACHE_SECONDS}"
        wanted: defaultdict[str, list[GridPlace]] = defaultdict(list)
        for place in dict.fromkeys(places):
            tile = f"{place.lat_tenths // _TILE_TENTHS}:{place.lon_tenths // _TILE_TENTHS}"
            wanted[f"{prefix}:{tile}"].append(place)

        tiles: dict[str, dict[str, list[list[int]]]] = {
            key: json.loads(text)
            for key, text in (await self._cache.get_many(list(wanted))).items()
        }
        found: dict[GridPlace, PlaceForecast] = {}
        missing: list[GridPlace] = []
        for key, members in wanted.items():
            for place in members:
                values = tiles.get(key, {}).get(_name(place))
                if values is None:
                    missing.append(place)
                else:
                    found[place] = PlaceForecast(start, values)

        fetched = await self._fetch_all(missing, start)
        for key, members in wanted.items():
            new = {_name(p): fetched[p].to_lists() for p in members if p in fetched}
            if new:
                text = json.dumps(tiles.get(key, {}) | new, separators=(",", ":"))
                await self._cache.put(key, text, _CACHE_SECONDS)
        return found | fetched

    async def _fetch_all(
        self, places: list[GridPlace], start: datetime
    ) -> dict[GridPlace, PlaceForecast]:
        if not places or not await self._budget.spend(len(places)):
            return {}
        slots = asyncio.Semaphore(_REQUESTS_AT_ONCE)

        async def fetch(batch: list[GridPlace]) -> dict[GridPlace, PlaceForecast]:
            async with slots:
                try:
                    return await self._fetch(batch, start)
                except ProviderError as error:
                    if error.failure is Failure.QUOTA:
                        return {}  # Asking again would only use up more of the quota.
                try:
                    return await self._fetch(batch, start)
                except ProviderError:
                    return {}

        batches = [
            places[i : i + _PLACES_PER_REQUEST] for i in range(0, len(places), _PLACES_PER_REQUEST)
        ]
        results: dict[GridPlace, PlaceForecast] = {}
        for result in await asyncio.gather(*map(fetch, batches)):
            results |= result
        return results

    async def _fetch(
        self, places: list[GridPlace], start: datetime
    ) -> dict[GridPlace, PlaceForecast]:
        params = {
            "latitude": ",".join(str(p.lat) for p in places),
            "longitude": ",".join(str(p.lon) for p in places),
            "hourly": ",".join(_VARIABLES),
            "wind_speed_unit": "mph",
            "precipitation_unit": "inch",
            "timeformat": "unixtime",
            "timezone": "GMT",
            "start_date": f"{start:%Y-%m-%d}",
            "end_date": f"{start + timedelta(days=WINDOW_DAYS - 1):%Y-%m-%d}",
        }
        response = await get(self._client, SERVICE, URL, params, _TIMEOUT_SECONDS)
        if response.status_code != 200:
            raise ProviderError(SERVICE, Failure.UNAVAILABLE)
        body = json_body(response, SERVICE)
        answers = body if isinstance(body, list) else [body]
        if len(answers) != len(places):
            raise ProviderError(SERVICE, Failure.UNAVAILABLE)
        try:
            return {
                place: _parse(answer, start) for place, answer in zip(places, answers, strict=True)
            }
        except KeyError, TypeError, ValueError, OverflowError:
            raise ProviderError(SERVICE, Failure.UNAVAILABLE) from None


def _parse(answer: dict[str, Any], start: datetime) -> PlaceForecast:
    units = answer["hourly_units"]
    if any(units[name] != unit for name, unit in _VARIABLES.items()):
        raise ValueError("unexpected units")
    hourly = answer["hourly"]
    times = hourly["time"]
    first = int(start.timestamp())
    if len(times) != _HOURS or times[0] != first or times[-1] != first + (_HOURS - 1) * 3600:
        raise ValueError("unexpected hours")
    showers = hourly["showers"]
    rain = [
        None if r is None or s is None else r + s
        for r, s in zip(hourly["rain"], showers, strict=True)
    ]
    return PlaceForecast(
        start,
        [
            _scaled(hourly["wind_speed_10m"], _WIND_SCALE),
            _scaled(hourly["wind_gusts_10m"], _WIND_SCALE),
            _scaled(rain, _WATER_SCALE),
            _scaled(hourly["snowfall"], _WATER_SCALE),
        ],
    )


def _scaled(values: Sequence[float | None], scale: int) -> list[int]:
    return [_MISSING if v is None else max(0, round(v * scale)) for v in values]


def _name(place: GridPlace) -> str:
    return f"{place.lat_tenths},{place.lon_tenths}"
