import asyncio
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from tests.payloads import Handler, open_meteo_answer, open_meteo_place
from truck_routing.features.weather.open_meteo import MAX_TRIP, OpenMeteo, PlaceForecast, _parse
from truck_routing.features.weather.sampling import GridPlace
from truck_routing.platform.cache import MemoryCache
from truck_routing.platform.outbound import new_client
from truck_routing.platform.weather_budget import Unlimited

NOW = datetime(2026, 12, 20, 12, tzinfo=UTC)
DEPARTURE = datetime(2026, 12, 21, 14, 30, tzinfo=UTC)
MIDNIGHT = datetime(2026, 12, 21, tzinfo=UTC)
CHICAGO, DENVER = GridPlace(419, -876), GridPlace(397, -1050)


def fetch(
    handler: Handler, places: Iterable[GridPlace], cache: MemoryCache | None = None
) -> dict[GridPlace, PlaceForecast]:
    async def run() -> dict[GridPlace, PlaceForecast]:
        async with new_client(httpx.MockTransport(handler)) as client:
            source = OpenMeteo(client, cache or MemoryCache(), lambda: NOW, Unlimited())
            return await source.forecasts(places, DEPARTURE)

    return asyncio.run(run())


def test_asks_for_imperial_units_over_whole_days_at_the_grid_places() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return open_meteo_answer(request)

    assert set(fetch(handler, [CHICAGO, DENVER, CHICAGO])) == {CHICAGO, DENVER}
    (request,) = seen
    query = request.url.params
    assert query["latitude"] == "41.9,39.7"
    assert query["longitude"] == "-87.6,-105.0"
    assert (query["start_date"], query["end_date"]) == ("2026-12-21", "2026-12-24")
    assert (query["wind_speed_unit"], query["precipitation_unit"]) == ("mph", "inch")
    assert request.headers["accept-encoding"] == "gzip"


def test_rain_and_showers_are_added_and_snow_stays_a_depth() -> None:
    forecast = fetch(
        lambda r: open_meteo_answer(r, wind=30.5, gust=41.2, rain=0.2, showers=0.05, snowfall=0.6),
        [CHICAGO],
    )[CHICAGO]
    weather = forecast.at(DEPARTURE)
    assert weather is not None
    assert weather.wind_mph == 30.5
    assert weather.gust_mph == 41.2
    assert weather.rain_in_per_hr == 0.25
    assert weather.snow_in_per_hr == 0.6


def test_wind_is_interpolated_but_rain_comes_from_the_hour_that_starts_or_contains_the_moment() -> (
    None
):
    answer = open_meteo_place(MIDNIGHT)
    answer["hourly"]["wind_speed_10m"][14:16] = [20.0, 40.0]
    answer["hourly"]["rain"][14:16] = [0.3, 0.7]  # what fell from 13 to 14, and from 14 to 15
    forecast = _parse(answer, MIDNIGHT)

    quarter_past = forecast.at(MIDNIGHT + timedelta(hours=14, minutes=15))
    assert quarter_past is not None
    assert quarter_past.wind_mph == pytest.approx(25)
    assert quarter_past.rain_in_per_hr == 0.7
    on_the_hour = forecast.at(MIDNIGHT + timedelta(hours=14))
    assert on_the_hour is not None
    assert (on_the_hour.wind_mph, on_the_hour.rain_in_per_hr) == (
        20,
        0.7,
    )  # the hour that starts now


@pytest.mark.parametrize("measure", ["wind", "rain", "showers", "snowfall"])
def test_a_missing_reading_makes_the_weather_unknown(measure: str) -> None:
    missing: dict[str, float | None] = {measure: None}
    forecast = fetch(lambda r: open_meteo_answer(r, **missing), [CHICAGO])[CHICAGO]
    assert forecast.at(DEPARTURE) is None


def test_a_missing_gust_does_not() -> None:
    forecast = fetch(lambda r: open_meteo_answer(r, gust=None), [CHICAGO])[CHICAGO]
    weather = forecast.at(DEPARTURE)
    assert weather is not None
    assert weather.gust_mph is None


def test_moments_outside_the_forecast_are_unknown() -> None:
    forecast = _parse(open_meteo_place(MIDNIGHT), MIDNIGHT)
    assert forecast.at(MIDNIGHT - timedelta(minutes=1)) is None
    assert forecast.at(MIDNIGHT + timedelta(hours=94, minutes=59)) is not None
    assert forecast.at(MIDNIGHT + timedelta(hours=95)) is None  # the next hour is not known


def test_the_longest_trip_fits_the_forecast() -> None:
    forecast = _parse(open_meteo_place(MIDNIGHT), MIDNIGHT)
    latest_departure = MIDNIGHT + timedelta(hours=23, minutes=59)
    assert forecast.at(latest_departure + MAX_TRIP) is not None


def test_nothing_is_asked_for_when_the_budget_is_spent() -> None:
    asked: list[int] = []

    class Spent:
        async def spend(self, places: int) -> bool:
            asked.append(places)
            return False

    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("no request expected")

    async def run() -> dict[GridPlace, PlaceForecast]:
        async with new_client(httpx.MockTransport(handler)) as client:
            source = OpenMeteo(client, MemoryCache(), lambda: NOW, Spent())
            return await source.forecasts([CHICAGO, DENVER], DEPARTURE)

    assert asyncio.run(run()) == {}
    assert asked == [2]


def test_a_failed_request_is_tried_once_more() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(500) if calls == 1 else open_meteo_answer(request)

    assert CHICAGO in fetch(handler, [CHICAGO])
    assert calls == 2


def timeout(request: httpx.Request) -> httpx.Response:
    raise httpx.ReadTimeout("slow", request=request)


def wrong_units(request: httpx.Request) -> httpx.Response:
    answer = open_meteo_place(MIDNIGHT)
    answer["hourly_units"]["snowfall"] = "cm"
    return httpx.Response(200, json=answer)


@pytest.mark.parametrize(
    ("handler", "calls"),
    [
        (lambda r: httpx.Response(503), 2),
        (timeout, 2),
        (wrong_units, 2),
        (lambda r: httpx.Response(200, json=[]), 2),
        (lambda r: httpx.Response(200, text="<html>"), 2),
        (lambda r: httpx.Response(400, json={"error": True, "reason": "bad"}), 2),
        (lambda r: httpx.Response(429), 1),  # asking again would use up more quota
    ],
)
def test_places_are_left_out_when_the_service_keeps_failing(handler: Handler, calls: int) -> None:
    seen = 0

    def counting(request: httpx.Request) -> httpx.Response:
        nonlocal seen
        seen += 1
        return handler(request)

    assert fetch(counting, [CHICAGO]) == {}
    assert seen == calls


def test_one_failed_batch_does_not_lose_the_others() -> None:
    places = [GridPlace(400, -900 + i) for i in range(150)]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.params["longitude"].startswith("-90.0"):
            return httpx.Response(500)
        return open_meteo_answer(request)

    assert set(fetch(handler, places)) == set(places[100:])


def test_cached_places_are_not_asked_for_again() -> None:
    cache = MemoryCache()
    nearby = GridPlace(418, -875)
    asked: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        asked.append(request.url.params["latitude"])
        return open_meteo_answer(request, wind=33.3, gust=None)

    first = fetch(handler, [CHICAGO, DENVER], cache)
    second = fetch(handler, [CHICAGO, DENVER, nearby], cache)
    third = fetch(handler, [CHICAGO, DENVER, nearby], cache)
    assert asked == ["41.9,39.7", "41.8"]
    assert set(third) == {CHICAGO, DENVER, nearby}
    assert first[CHICAGO].at(DEPARTURE) == second[CHICAGO].at(DEPARTURE)
