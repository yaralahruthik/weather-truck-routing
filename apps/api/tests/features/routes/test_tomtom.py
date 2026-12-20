import asyncio
import traceback
from collections.abc import Callable
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

import httpx
import pytest

from tests.payloads import Handler, arc, tomtom_route
from truck_routing.features.routes.domain import NoRouteError, Route
from truck_routing.features.routes.tomtom import TomTom, parse_route
from truck_routing.platform.outbound import new_client
from truck_routing.platform.providers import Failure, ProviderError

A, B = (40.0, -90.0), (41.0, -86.0)
NOW = datetime(2026, 12, 20, 12, tzinfo=UTC)
DEPARTURE = datetime(2026, 12, 21, 8, tzinfo=timezone(timedelta(hours=-6)))
SECRET = "very-secret-key"

STRAIGHT = tomtom_route(arc(A, B, 0), 360_000, 12_000)
NORTH = tomtom_route(arc(A, B, 0.2), 400_000, 13_000)
SOUTH = tomtom_route(arc(A, B, -0.2), 410_000, 14_000)
NEAR_COPY = tomtom_route(arc(A, B, 0.0005), 360_500, 12_100)


def plan(
    handler: Handler, departure: datetime = DEPARTURE, destination: tuple[float, float] = B
) -> tuple[Route, ...]:
    async def run() -> tuple[Route, ...]:
        async with new_client(httpx.MockTransport(handler)) as client:
            return await TomTom(client, SECRET, lambda: NOW).routes(
                A, destination, departure, 80_000
            )

    return asyncio.run(run())


def answers(*bodies: Any) -> tuple[Handler, list[httpx.Request]]:
    """Give each answer in turn: a list of routes, or a response."""
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        body = bodies[len(seen) - 1]
        if isinstance(body, httpx.Response):
            return body
        return httpx.Response(200, json={"formatVersion": "0.0.12", "routes": body})

    return handler, seen


def test_asks_for_a_loaded_truck_at_the_origins_local_time() -> None:
    handler, seen = answers([STRAIGHT, NORTH, SOUTH])
    assert len(plan(handler)) == 3
    (request,) = seen
    assert request.url.path == (
        "/routing/1/calculateRoute/40.00000,-90.00000:41.00000,-86.00000/json"
    )
    query = request.url.params
    assert query["travelMode"] == "truck"
    assert query["vehicleWeight"] == "36287"
    assert query["vehicleMaxSpeed"] == "105"
    assert query["maxAlternatives"] == "5"
    assert query["departAt"] == "2026-12-21T08:00:00-06:00"
    assert query.get_list("avoid") == ["ferries", "borderCrossings"]
    assert query.get_list("extendedRouteRepresentation") == ["travelTime", "distance"]


def test_a_long_trip_asks_for_fewer_alternatives_to_avoid_a_timeout() -> None:
    handler, seen = answers([STRAIGHT, NORTH, SOUTH])
    plan(handler, destination=(34.05, -118.24))
    assert seen[0].url.params["maxAlternatives"] == "2"


def test_a_departure_that_is_now_or_just_past_is_left_out() -> None:
    handler, seen = answers([STRAIGHT, NORTH, SOUTH])
    plan(handler, NOW - timedelta(minutes=30))
    assert "departAt" not in seen[0].url.params


def test_detours_are_tried_on_each_side_until_there_are_three_routes() -> None:
    handler, seen = answers([STRAIGHT, NEAR_COPY], [NORTH], [SOUTH])
    routes = plan(handler)
    assert [round(r.seconds) for r in routes] == [12_000, 13_000, 14_000]
    places = [request.url.path.split("/")[-2].split(":")[1] for request in seen[1:]]
    north, south = (
        [float(v) for v in p.removeprefix("circle(").removesuffix(")").split(",")] for p in places
    )
    assert north[0] > 40.5 > south[0]
    assert north[2] == south[2] == pytest.approx(0.08 * 356_000, rel=0.02)
    assert [r.url.params["maxAlternatives"] for r in seen] == ["5", "0", "0"]


def test_never_makes_more_than_three_requests() -> None:
    handler, seen = answers([STRAIGHT], [NEAR_COPY], [NEAR_COPY])
    assert len(plan(handler)) == 1
    assert len(seen) == 3


def test_routes_already_found_survive_a_failed_detour() -> None:
    handler, seen = answers([STRAIGHT, NORTH], httpx.Response(429))
    assert len(plan(handler)) == 2
    assert len(seen) == 2


def no_route() -> httpx.Response:
    return httpx.Response(
        400,
        json={
            "formatVersion": "0.0.12",
            "detailedError": {"code": "NO_ROUTE_FOUND", "message": "No route found."},
        },
    )


def test_a_detour_that_cannot_be_reached_is_skipped() -> None:
    handler, seen = answers([STRAIGHT], no_route(), [SOUTH])
    assert len(plan(handler)) == 2
    assert len(seen) == 3


def test_no_route() -> None:
    handler, _ = answers(no_route())
    with pytest.raises(NoRouteError):
        plan(handler)


def raises(error: type[httpx.TransportError]) -> Handler:
    def handler(request: httpx.Request) -> httpx.Response:
        raise error(f"failed for {request.url}", request=request)

    return handler


def replies(make: Callable[[], httpx.Response]) -> Handler:
    return lambda request: make()


@pytest.mark.parametrize(
    ("handler", "failure"),
    [
        (replies(lambda: httpx.Response(429)), Failure.QUOTA),
        (replies(lambda: httpx.Response(403)), Failure.UNAVAILABLE),
        (replies(lambda: httpx.Response(500)), Failure.UNAVAILABLE),
        (replies(lambda: httpx.Response(400, json={"error": "bad"})), Failure.UNAVAILABLE),
        (replies(lambda: httpx.Response(200, text="oops")), Failure.UNAVAILABLE),
        (replies(lambda: httpx.Response(200, json={"routes": [{}]})), Failure.UNAVAILABLE),
        (raises(httpx.ReadTimeout), Failure.TIMEOUT),
        (raises(httpx.ConnectError), Failure.UNAVAILABLE),
    ],
)
def test_failures_never_reveal_the_key(handler: Handler, failure: Failure) -> None:
    with pytest.raises(ProviderError) as caught:
        plan(handler)
    assert caught.value.failure is failure
    assert SECRET not in "".join(traceback.format_exception(caught.value))


def test_distance_and_time_follow_the_progress_entries() -> None:
    # Slow for the first half of the road, then fast.
    points = arc(A, B, 0.1, count=101)
    route = tomtom_route(points, 400_000, 14_000)
    route["progress"].insert(
        1, {"pointIndex": 50, "distanceInMeters": 200_000, "travelTimeInSeconds": 10_000}
    )
    parsed = parse_route(route)
    miles = 400_000 / 1609.344
    assert parsed.miles == pytest.approx(miles)
    assert parsed.seconds == 14_000
    assert parsed.at(miles / 2).seconds == pytest.approx(10_000, abs=1)
    assert parsed.at(miles / 4).seconds == pytest.approx(5_000, rel=0.01)
    assert parsed.at(miles * 3 / 4).seconds == pytest.approx(12_000, rel=0.01)


def test_missing_progress_falls_back_to_the_totals() -> None:
    route = tomtom_route(arc(A, B, 0.1), 400_000, 14_000)
    del route["progress"]
    parsed = parse_route(route)
    assert parsed.at(parsed.miles / 2).seconds == pytest.approx(7_000, rel=0.01)


def test_the_repeated_point_between_two_legs_is_harmless() -> None:
    points = arc(A, B, 0.1, count=41)
    route = tomtom_route(points, 400_000, 14_000)
    first = tomtom_route(points[:21], 200_000, 7_000)["legs"]
    second = tomtom_route(points[20:], 200_000, 7_000)["legs"]
    route["legs"] = first + second
    route["progress"] = [
        {"pointIndex": 0, "distanceInMeters": 0, "travelTimeInSeconds": 0},
        {"pointIndex": 20, "distanceInMeters": 200_000, "travelTimeInSeconds": 7_000},
        {"pointIndex": 21, "distanceInMeters": 200_000, "travelTimeInSeconds": 7_000},
        {"pointIndex": 41, "distanceInMeters": 400_000, "travelTimeInSeconds": 14_000},
    ]
    parsed = parse_route(route)
    assert parsed.seconds == 14_000
    assert parsed.at(parsed.miles / 2).seconds == pytest.approx(7_000, abs=5)
