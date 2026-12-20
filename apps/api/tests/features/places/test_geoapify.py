import asyncio
from typing import Any

import httpx
import pytest

from tests.payloads import Handler, geoapify_result
from truck_routing.features.places.geoapify import Geoapify, Suggestion
from truck_routing.platform.cache import MemoryCache
from truck_routing.platform.outbound import new_client
from truck_routing.platform.providers import Failure, ProviderError


def suggest(handler: Handler, text: str, cache: MemoryCache | None = None) -> list[Suggestion]:
    async def run() -> list[Suggestion]:
        async with new_client(httpx.MockTransport(handler)) as client:
            return await Geoapify(client, "key", cache or MemoryCache()).suggest(text)

    return asyncio.run(run())


def found(*results: dict[str, Any]) -> Handler:
    return lambda request: httpx.Response(200, json={"results": list(results)})


def test_a_city_gets_a_short_label_and_its_time_zone() -> None:
    assert suggest(found(geoapify_result()), "denv") == [
        Suggestion("51abc", "Denver, CO", 39.7392, -104.9848, "America/Denver")
    ]


def test_an_address_keeps_its_full_label_without_the_country() -> None:
    address = geoapify_result(
        result_type="building",
        formatted="233 South Wacker Drive, Chicago, IL 60606, United States of America",
        lat=41.8789,
        lon=-87.6359,
    )
    (suggestion,) = suggest(found(address), "233 s wacker")
    assert suggestion.label == "233 South Wacker Drive, Chicago, IL 60606"
    assert suggestion.time_zone == "America/Chicago"


def test_repeats_and_places_outside_the_lower_48_are_dropped() -> None:
    results = [
        geoapify_result(),
        geoapify_result(place_id="other"),
        geoapify_result(city="Anchorage", state_code="AK", lat=61.2, lon=-149.9),
    ]
    assert [s.id for s in suggest(found(*results), "denver")] == ["51abc"]


def test_the_search_is_limited_to_the_lower_48() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["filter"] == "rect:-125.0,24.3,-66.9,49.5|countrycode:us"
        return httpx.Response(200, json={"results": []})

    assert suggest(handler, "denver") == []


def test_the_same_text_is_only_looked_up_once() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return found(geoapify_result())(request)

    cache = MemoryCache()
    assert suggest(handler, "Denver ", cache) == suggest(handler, " denver", cache)
    assert calls == 1


@pytest.mark.parametrize(
    ("response", "failure"),
    [
        (httpx.Response(429), Failure.QUOTA),
        (httpx.Response(401), Failure.UNAVAILABLE),
        (httpx.Response(400), Failure.UNAVAILABLE),
        (httpx.Response(200, json={}), Failure.UNAVAILABLE),
    ],
)
def test_failures(response: httpx.Response, failure: Failure) -> None:
    with pytest.raises(ProviderError) as caught:
        suggest(lambda request: response, "denver")
    assert caught.value.failure is failure
