import asyncio
import logging
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest

from tests.payloads import arc, geoapify_result, open_meteo_answer, tomtom_route
from truck_routing.features.corridor.signing import sign_corridor
from truck_routing.platform import services
from truck_routing.platform.asgi import application
from truck_routing.platform.outbound import new_client
from truck_routing.platform.services import Services

SIGNING_KEY = b"signing-secret"
NOW = datetime(2026, 12, 20, 12, tzinfo=UTC)
CHICAGO, DENVER = (41.8781, -87.6298), (39.7392, -104.9903)
LIVE = {
    "originLat": CHICAGO[0],
    "originLon": CHICAGO[1],
    "destinationLat": DENVER[0],
    "destinationLon": DENVER[1],
    "departure": "2026-12-23T08:00",
    "loadWeightLb": 32_000,
}
DEMO = {
    "demoTrip": "denver-chicago",
    "scenario": "crosswind",
    "departure": "2026-12-23T08:00",
    "loadWeightLb": 30_000,
}


class Outside:
    """The outside services, answering well unless a test changes something."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.weather: dict[str, float | None] = {}
        self.weather_by_request: list[dict[str, float | None]] = []
        """If given, replaces `weather` for this many requests, in order."""
        self.broken: dict[str, httpx.Response | Exception] = {}
        self.routes = [
            tomtom_route(arc(CHICAGO, DENVER, bulge), metres, seconds)
            for bulge, metres, seconds in (
                (0, 1_600_000, 57_000),
                (0.1, 1_700_000, 60_000),
                (-0.1, 1_750_000, 62_000),
            )
        ]

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        host = request.url.host
        if (answer := self.broken.get(host)) is not None:
            if isinstance(answer, Exception):
                raise answer
            return answer
        if host == "api.tomtom.com":
            return httpx.Response(200, json={"routes": self.routes})
        if host == "api.open-meteo.com":
            weather = self.weather_by_request.pop(0) if self.weather_by_request else self.weather
            return open_meteo_answer(request, **weather)
        return httpx.Response(200, json={"results": [geoapify_result()]})

    @property
    def places_asked(self) -> int:
        return sum(
            len(r.url.params["latitude"].split(","))
            for r in self.requests
            if r.url.host == "api.open-meteo.com"
        )


class Refuses:
    async def allows(self, action: str, visitor: str) -> bool:
        return False


@pytest.fixture
def outside() -> Iterator[Outside]:
    fake = Outside()
    use(fake)
    yield fake


def use(outside: Outside, **changes: Any) -> None:
    settings: dict[str, Any] = {
        "tomtom_key": "tt-secret",
        "geoapify_key": "geo-secret",
        "signing_key": SIGNING_KEY,
    } | changes
    services.use(
        Services(
            new_client=lambda: new_client(httpx.MockTransport(outside)),
            now=lambda: NOW,
            **settings,
        )
    )


def get(
    path: str, params: dict[str, Any] | None = None, headers: dict[str, str] | None = None
) -> httpx.Response:
    """Goes through the real ASGI application, as a request to the Worker does."""

    async def run() -> httpx.Response:
        transport = httpx.ASGITransport(application)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.get(f"/api/{path}", params=params, headers=headers)

    return asyncio.run(run())


def signed(points: str, departure: str) -> dict[str, Any]:
    signature = sign_corridor(SIGNING_KEY, points, datetime.fromisoformat(departure))
    return {"points": points, "departure": departure, "signature": signature}


def error(response: httpx.Response, status: int) -> dict[str, Any]:
    assert response.status_code == status, response.text
    body: dict[str, Any] = response.json()
    assert set(body) == {"code", "message", "fields"}
    assert "secret" not in response.text
    return body


def test_health(outside: Outside) -> None:
    assert get("health").json() == {"ok": True}


# Places


def test_places(outside: Outside) -> None:
    assert get("places", {"text": "denv"}).json() == {
        "places": [
            {
                "id": "51abc",
                "label": "Denver, CO",
                "lat": 39.7392,
                "lon": -104.9848,
                "timeZone": "America/Denver",
            }
        ]
    }


def test_places_need_three_characters(outside: Outside) -> None:
    body = error(get("places", {"text": "de"}), 422)
    assert body["fields"][0]["field"] == "text"
    assert outside.requests == []


# Live plans


def test_a_live_plan(outside: Outside) -> None:
    response = get("trip-plan", LIVE)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    plan = response.json()

    assert plan["sources"] == {
        "routeSource": "live",
        "weatherSource": "live",
        "scenario": None,
    }
    assert plan["departure"] == "2026-12-23T14:00:00Z"
    assert plan["departureTimeZone"] == "America/Chicago"
    assert plan["arrivalTimeZone"] == "America/Denver"
    assert plan["assumptions"] == {
        "grossWeightLb": 67_000,
        "emptyTruckWeightLb": 35_000,
        "speedMph": 65,
        "restBreaksIncluded": False,
    }
    assert [r["id"] for r in plan["routes"]] == ["route-1", "route-2", "route-3"]
    assert plan["recommendation"] == {
        "outcome": "recommended",
        "bestRouteId": "route-1",
        "ranking": ["route-1", "route-2", "route-3"],
        "decidedBy": "travel_time",
    }

    route = plan["routes"][0]
    assert route["miles"] == 994.2
    assert route["travelSeconds"] == 57_000
    assert route["arrival"] == "2026-12-24T05:50:00Z"
    assert route["geometry"][0] == [-87.6298, 41.8781]
    assert route["geometry"][-1] == [-104.9903, 39.7392]
    assert sum(route["milesByLevel"].values()) == pytest.approx(994.2, abs=0.1)
    first, *_, last = route["checkpoints"]
    assert first["eta"] == "2026-12-23T14:00:00Z"
    assert last["eta"] == route["arrival"]
    assert (first["timeZone"], last["timeZone"]) == ("America/Chicago", "America/Denver")
    assert first["weather"] == {
        "windMph": 10,
        "gustMph": 15,
        "rainInPerHr": 0,
        "snowInPerHr": 0,
    }
    assert (first["riskLevel"], first["causes"]) == ("low", [])


def test_the_truck_is_heavier_than_its_load(outside: Outside) -> None:
    get("trip-plan", LIVE)
    assert outside.requests[0].url.params["vehicleWeight"] == str(round(67_000 * 0.45359237))


@pytest.mark.parametrize(("load", "level"), [(30_000, "severe"), (30_001, "no_travel")])
def test_the_load_rules_use_the_load_weight(outside: Outside, load: int, level: str) -> None:
    outside.weather = {"wind": 50}
    plan = get("trip-plan", LIVE | {"loadWeightLb": load}).json()
    checkpoint = plan["routes"][0]["checkpoints"][3]
    assert checkpoint["riskLevel"] == level
    assert checkpoint["causes"] == ["wind"]
    assert checkpoint["loadRuleApplied"] is (level == "no_travel")
    expected = "least_bad" if level == "no_travel" else "recommended"
    assert plan["recommendation"]["outcome"] == expected


def test_missing_weather_is_unknown_and_withholds_the_recommendation(outside: Outside) -> None:
    outside.broken["api.open-meteo.com"] = httpx.Response(429)
    plan = get("trip-plan", LIVE).json()
    assert plan["recommendation"] == {
        "outcome": "withheld",
        "bestRouteId": None,
        "ranking": [],
        "decidedBy": None,
    }
    route = plan["routes"][0]
    assert route["averageRisk"] is None
    assert route["milesByLevel"]["unknown"] == pytest.approx(route["miles"], abs=0.1)
    assert route["checkpoints"][0]["weather"] is None
    assert route["checkpoints"][0]["riskLevel"] is None


def test_live_routes_can_meet_simulated_weather(outside: Outside) -> None:
    plan = get("trip-plan", LIVE | {"scenario": "closed"}).json()
    assert plan["sources"] == {
        "routeSource": "live",
        "weatherSource": "simulated",
        "scenario": "closed",
    }
    assert plan["recommendation"]["outcome"] == "least_bad"
    assert outside.places_asked == 0


@pytest.mark.parametrize(
    ("answer", "status", "code"),
    [
        (httpx.Response(429), 503, "provider_quota"),
        (httpx.Response(500), 502, "provider_unavailable"),
        (httpx.ReadTimeout("https://api.tomtom.com?key=tt-secret"), 504, "provider_timeout"),
        (
            httpx.Response(400, json={"detailedError": {"code": "NO_ROUTE_FOUND"}}),
            422,
            "no_route",
        ),
    ],
)
def test_routing_failures(
    outside: Outside,
    caplog: pytest.LogCaptureFixture,
    answer: httpx.Response | Exception,
    status: int,
    code: str,
) -> None:
    outside.broken["api.tomtom.com"] = answer
    with caplog.at_level(logging.WARNING):
        assert error(get("trip-plan", LIVE), status)["code"] == code
    assert "secret" not in caplog.text


def test_keys_are_not_logged_on_success(outside: Outside, caplog: pytest.LogCaptureFixture) -> None:
    caplog.handler.setLevel(logging.DEBUG)
    get("trip-plan", LIVE)
    get("places", {"text": "denver"})
    assert "secret" not in caplog.text


def test_a_missing_key_is_reported_as_unavailable(outside: Outside) -> None:
    use(outside, tomtom_key=None)
    assert error(get("trip-plan", LIVE), 502)["code"] == "provider_unavailable"


def test_a_trip_over_71_hours_is_refused(outside: Outside) -> None:
    outside.routes = [tomtom_route(arc(CHICAGO, DENVER, 0), 1_600_000, 72 * 3600)]
    assert error(get("trip-plan", LIVE), 422)["code"] == "trip_too_long"


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"loadWeightLb": 45_001}, "loadWeightLb"),
        ({"loadWeightLb": -1}, "loadWeightLb"),
        ({"spacingMiles": 20}, "spacingMiles"),
        ({"departure": "2026-12-20T04:59"}, "departure"),
        ({"departure": "2027-01-02T08:00"}, "departure"),
        ({"departure": "2026-12-23T08:00Z"}, "departure"),
        ({"departure": "soon"}, "departure"),
        ({"originLat": 91}, "originLat"),
        ({"originLat": 43.65, "originLon": -79.38}, None),  # Toronto
        ({"destinationLat": CHICAGO[0], "destinationLon": CHICAGO[1]}, None),
        ({"demoTrip": "denver-chicago"}, None),
        ({"scenario": "tornado"}, "scenario"),
    ],
)
def test_invalid_plans(outside: Outside, changes: dict[str, Any], field: str | None) -> None:
    body = error(get("trip-plan", LIVE | changes), 422)
    assert body["code"] == "invalid_input"
    assert body["fields"][0]["field"] == field
    assert outside.requests == []


def test_coordinates_are_needed(outside: Outside) -> None:
    params = {k: v for k, v in LIVE.items() if k != "originLon"}
    assert error(get("trip-plan", params), 422)["message"] == "Choose an origin and a destination."


@pytest.mark.parametrize("spacing", [10, 25, 50])
def test_spacing(outside: Outside, spacing: int) -> None:
    checkpoints = get("trip-plan", LIVE | {"spacingMiles": spacing}).json()["routes"][0][
        "checkpoints"
    ]
    assert checkpoints[1]["milesFromStart"] == spacing


def test_rate_limits(outside: Outside) -> None:
    use(outside, limiter=Refuses())
    for path, params in (
        ("trip-plan", LIVE),
        ("places", {"text": "denver"}),
        (
            "corridor-weather",
            signed("41.9,-87.6", "2026-12-23T14:00:00Z"),
        ),
    ):
        assert error(get(path, params), 429)["code"] == "too_many_requests"
    assert outside.requests == []


# Demo plans


def test_a_demo_plan_uses_no_outside_service(outside: Outside) -> None:
    plan = get("trip-plan", DEMO).json()
    assert outside.requests == []
    assert plan["sources"] == {
        "routeSource": "demo",
        "weatherSource": "simulated",
        "scenario": "crosswind",
    }
    assert plan["assumptions"]["speedMph"] == 55
    assert plan["departureTimeZone"] == "America/Denver"
    assert plan["recommendation"]["bestRouteId"] == "route-2"


def test_a_demo_link_never_goes_stale(outside: Outside) -> None:
    assert get("trip-plan", DEMO | {"departure": "2024-02-01T08:00"}).status_code == 200


def test_the_simulation_options_can_all_be_planned(outside: Outside) -> None:
    options = get("simulation").json()
    assert len(options["scenarios"]) == 4
    for trip in options["demoTrips"]:
        for scenario in options["scenarios"]:
            changes = {"demoTrip": trip["id"], "scenario": scenario["id"]}
            assert get("trip-plan", DEMO | changes).status_code == 200


# Corridor weather


def corridor_params(plan: dict[str, Any]) -> dict[str, Any]:
    params = {
        "points": plan["corridorPoints"],
        "departure": plan["departure"],
        "signature": plan["corridorSignature"],
    }
    if plan["sources"]["scenario"]:
        params |= {
            name: plan[name]
            for name in ("originLat", "originLon", "destinationLat", "destinationLon")
        }
        params["scenario"] = plan["sources"]["scenario"]
    return params


def test_live_corridor_weather(outside: Outside) -> None:
    outside.weather = {"wind": 21.25, "rain": 0.1234, "gust": None}
    plan = get("trip-plan", LIVE).json()
    corridor = get("corridor-weather", corridor_params(plan)).json()
    assert corridor["weatherSource"] == "live"
    assert corridor["departure"] == plan["departure"]
    points = corridor["points"]
    assert 40 <= len(points) <= 120
    assert all(lon < 0 < lat for lon, lat in points)
    for measure in ("windMph", "gustMph", "rainInPerHr", "snowInPerHr"):
        assert len(corridor[measure]) == 49
        assert {len(hour) for hour in corridor[measure]} == {len(points)}
    assert corridor["rainInPerHr"][0][0] == 0.123
    assert corridor["gustMph"][0][0] is None


def test_the_corridor_reuses_the_plans_forecasts(outside: Outside) -> None:
    plan = get("trip-plan", LIVE).json()
    for_plan = outside.places_asked
    points = plan["corridorPoints"].count(";") + 1
    get("corridor-weather", corridor_params(plan))
    for_corridor = outside.places_asked - for_plan
    assert for_corridor < points
    assert outside.places_asked <= 370


def test_simulated_corridor_weather_matches_the_checkpoints(outside: Outside) -> None:
    plan = get("trip-plan", DEMO | {"scenario": "closed"}).json()
    corridor = get("corridor-weather", corridor_params(plan)).json()
    assert corridor["scenario"] == "closed"
    assert outside.requests == []
    assert max(wind for hour in corridor["windMph"] for wind in hour) > 45


def test_live_weather_is_only_for_corridors_that_a_live_plan_gave_out(outside: Outside) -> None:
    valid = corridor_params(get("trip-plan", LIVE).json())
    simulated = get("trip-plan", LIVE | {"scenario": "calm"}).json()
    outside.requests.clear()
    assert simulated["corridorSignature"] is None
    for changes in (
        {"signature": ""},
        {"signature": "é" * 10},
        {"points": valid["points"] + ";40.0,-90.0"},
        {"departure": "2026-12-23T15:00:00Z"},
    ):
        error(get("corridor-weather", valid | changes), 422)
    del valid["signature"]
    error(get("corridor-weather", valid), 422)
    assert outside.requests == []


@pytest.mark.parametrize(
    "ends",
    [
        (40.71, -74.01, 24.56, -81.78),  # New York to Key West
        (42.36, -71.06, 44.91, -66.99),  # Boston to Eastport
        (40.71, -74.01, 43.37, -124.22),  # New York to Coos Bay
    ],
)
def test_corridors_at_the_edge_of_the_country_are_accepted(
    outside: Outside, ends: tuple[float, float, float, float]
) -> None:
    outside.routes = [tomtom_route(arc(ends[:2], ends[2:], 0), 2_000_000, 80_000)]
    names = ("originLat", "originLon", "destinationLat", "destinationLon")
    plan = get("trip-plan", LIVE | dict(zip(names, ends, strict=True))).json()
    response = get("corridor-weather", corridor_params(plan))
    assert response.status_code == 200, response.text


def test_the_weather_budget_is_shared_but_simulated_trips_do_not_need_it(
    outside: Outside,
) -> None:
    class Spent:
        async def spend(self, places: int) -> bool:
            return False

    use(outside, weather_budget=Spent())
    assert get("trip-plan", LIVE).json()["recommendation"]["outcome"] == "withheld"
    assert outside.places_asked == 0
    plan = get("trip-plan", DEMO).json()
    assert plan["recommendation"]["outcome"] == "recommended"
    assert get("corridor-weather", corridor_params(plan)).status_code == 200


def test_a_partial_corridor_is_not_kept_by_the_browser(outside: Outside) -> None:
    params = corridor_params(get("trip-plan", LIVE).json())
    assert "max-age" in get("corridor-weather", params).headers["cache-control"]
    use(outside)  # An empty cache.
    outside.weather = {"rain": None}
    outside.weather_by_request = [{}, {"rain": None}]
    partial = get("corridor-weather", params)
    assert partial.status_code == 200
    assert any(value is None for hour in partial.json()["rainInPerHr"] for value in hour)
    assert partial.headers["cache-control"] == "no-store"


@pytest.mark.parametrize(
    ("address", "visitor"),
    [
        ("203.0.113.9", "203.0.113.9"),
        ("2001:db8:1:2:3:4:5:6", "2001:db8:1:2::/64"),
        ("2001:db8:1:2:ffff::1", "2001:db8:1:2::/64"),
        ("not an address", "not an address"),
    ],
)
def test_one_ipv6_network_is_one_visitor(outside: Outside, address: str, visitor: str) -> None:
    seen: list[str] = []

    class Remembers:
        async def allows(self, action: str, visitor: str) -> bool:
            seen.append(visitor)
            return True

    use(outside, limiter=Remembers())
    get("trip-plan", DEMO, headers={"cf-connecting-ip": address})
    assert seen == [visitor]


@pytest.mark.parametrize("path", ["nope", "trip-plan/1", ""])
def test_unknown_paths_use_the_error_shape(outside: Outside, path: str) -> None:
    assert error(get(path), 404)["code"] == "not_found"


@pytest.mark.parametrize(
    "changes",
    [
        {"points": ""},
        {"points": "41.9"},
        {"points": "nan,nan"},
        {"points": "51.5,-0.1"},
        {"points": ";".join(["41.9,-87.6"] * 121)},
        {"departure": "2026-12-23T14:00:00"},
        {"departure": "2027-03-01T14:00:00Z"},
        {"scenario": "calm"},  # needs the trip's coordinates
    ],
)
def test_invalid_corridor_requests(outside: Outside, changes: dict[str, Any]) -> None:
    valid = signed("41.9,-87.6", "2026-12-23T14:00:00Z")
    assert error(get("corridor-weather", valid | changes), 422)["code"] == "invalid_input"
    assert outside.requests == []


def test_a_corridor_without_any_weather_is_an_error(outside: Outside) -> None:
    outside.broken["api.open-meteo.com"] = httpx.Response(500)
    params = signed("41.9,-87.6", "2026-12-23T14:00:00Z")
    assert error(get("corridor-weather", params), 502)["code"] == "provider_unavailable"
