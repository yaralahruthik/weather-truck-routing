import math
import subprocess
import sys
from datetime import UTC, datetime
from itertools import combinations, pairwise
from zoneinfo import ZoneInfo

import pytest

from truck_routing.features.recommendation.domain import (
    Outcome,
    Recommendation,
    RouteRisk,
    assess_route,
    recommend,
)
from truck_routing.features.risk.domain import RiskLevel
from truck_routing.features.routes.distinct import distinct_routes
from truck_routing.features.routes.domain import RoutePoint, place_checkpoints
from truck_routing.features.simulation.demo_routes import DEMO_TRIPS, DemoTrip, Place, demo_routes
from truck_routing.features.simulation.domain import Scenario, SimulatedWeather

LOW, MODERATE, HIGH, SEVERE, NO_TRAVEL = RiskLevel
DENVER_CHICAGO, CHICAGO_ATLANTA = DEMO_TRIPS
DEPARTURE = datetime(2026, 12, 21, 14, tzinfo=UTC)

each_trip = pytest.mark.parametrize("trip", DEMO_TRIPS, ids=lambda trip: trip.id)


def miles_apart(a: RoutePoint | Place, b: RoutePoint | Place) -> float:
    lat_a, lat_b = math.radians(a.lat), math.radians(b.lat)
    half_lon = math.radians(b.lon - a.lon) / 2
    h = math.sin((lat_b - lat_a) / 2) ** 2
    h += math.cos(lat_a) * math.cos(lat_b) * math.sin(half_lon) ** 2
    return 2 * 3958.8 * math.asin(math.sqrt(h))


def test_the_trips_are_denver_to_chicago_and_chicago_to_atlanta() -> None:
    assert [trip.name for trip in DEMO_TRIPS] == ["Denver to Chicago", "Chicago to Atlanta"]


@each_trip
def test_time_zones_are_real(trip: DemoTrip) -> None:
    for place in (trip.origin, trip.destination):
        assert ZoneInfo(place.time_zone).key == place.time_zone


@each_trip
def test_each_trip_has_three_distinct_routes_fastest_first(trip: DemoTrip) -> None:
    routes = demo_routes(trip)
    assert len(routes) == 3
    assert distinct_routes(routes) == routes


@each_trip
def test_routes_share_endpoints_near_the_cities(trip: DemoTrip) -> None:
    routes = demo_routes(trip)
    assert len({(r.points[0].lat, r.points[0].lon) for r in routes}) == 1
    assert len({(r.points[-1].lat, r.points[-1].lon) for r in routes}) == 1
    assert miles_apart(routes[0].points[0], trip.origin) < 2
    assert miles_apart(routes[0].points[-1], trip.destination) < 2


@each_trip
def test_miles_match_the_geometry_without_implausible_jumps(trip: DemoTrip) -> None:
    for route in demo_routes(trip):
        for a, b in pairwise(route.points):
            assert b.miles - a.miles == pytest.approx(miles_apart(a, b), abs=0.01)
            # Simplified geometry has no points along a straight, and I-55 has one of 30 miles.
            assert 0 < b.miles - a.miles < 31


@each_trip
def test_routes_never_double_back(trip: DemoTrip) -> None:
    for route in demo_routes(trip):
        every_half_mile = [route.at(step / 2) for step in range(int(route.miles * 2))]
        for a, b in combinations(every_half_mile, 2):
            if b.miles - a.miles > 3 and abs(b.lat - a.lat) < 0.02:
                assert miles_apart(a, b) > 0.5, f"returns to {a} at {b}"


@each_trip
def test_times_assume_55_mph(trip: DemoTrip) -> None:
    for route in demo_routes(trip):
        for point in route.points:
            assert point.seconds == pytest.approx(point.miles / 55 * 3600)


def test_geometry_is_not_read_until_it_is_needed() -> None:
    # Workers limit the time that start-up may take. A new process has nothing cached.
    code = (
        "import truck_routing.features.simulation.demo_routes as d; "
        "assert d._geometry.cache_info().currsize == 0; "
        "d.demo_routes(d.DEMO_TRIPS[0]); "
        "assert d._geometry.cache_info().currsize == 1"
    )
    subprocess.run([sys.executable, "-c", code], check=True)


def simulate(
    trip: DemoTrip, scenario: Scenario, load: float = 20_000, spacing: int = 25
) -> list[RouteRisk]:
    """The risk of each Demo Route."""
    origin, destination = trip.origin, trip.destination
    weather = SimulatedWeather(
        scenario, (origin.lat, origin.lon), (destination.lat, destination.lon), DEPARTURE
    )
    risks = []
    for route in demo_routes(trip):
        checkpoints = place_checkpoints(route, spacing, DEPARTURE)
        risks.append(
            assess_route(checkpoints, [weather.at(c.lat, c.lon, c.eta) for c in checkpoints], load)
        )
    return risks


def result(trip: DemoTrip, scenario: Scenario, load: float = 20_000) -> Recommendation:
    return recommend(simulate(trip, scenario, load))


@each_trip
def test_calm_is_all_low_so_the_fastest_route_is_recommended(trip: DemoTrip) -> None:
    for risk in simulate(trip, Scenario.CALM, load=45_000):
        assert risk.miles_by_level[LOW] == pytest.approx(
            risk.travel_time.total_seconds() / 3600 * 55
        )
        assert risk.average_risk == 0
    recommendation = result(trip, Scenario.CALM, load=45_000)
    assert recommendation.outcome is Outcome.RECOMMENDED
    assert recommendation.ranking == (0, 1, 2)


@each_trip
def test_crosswind_turns_severe_into_no_travel_above_30_000_lb(trip: DemoTrip) -> None:
    at_limit = simulate(trip, Scenario.CROSSWIND, load=30_000)[0].miles_by_level
    over_limit = simulate(trip, Scenario.CROSSWIND, load=30_001)[0].miles_by_level
    assert at_limit[SEVERE] >= 50
    assert at_limit[NO_TRAVEL] == 0
    assert over_limit == at_limit | {SEVERE: 0, NO_TRAVEL: at_limit[SEVERE]}


@each_trip
def test_crosswind_turns_high_into_severe_above_40_000_lb(trip: DemoTrip) -> None:
    at_limit = simulate(trip, Scenario.CROSSWIND, load=40_000)[0].miles_by_level
    over_limit = simulate(trip, Scenario.CROSSWIND, load=40_001)[0].miles_by_level
    assert at_limit[HIGH] >= 50
    assert at_limit[SEVERE] == 0
    assert over_limit == at_limit | {HIGH: 0, SEVERE: at_limit[HIGH]}


@pytest.mark.parametrize("load", [30_000, 30_001, 40_000, 40_001])
def test_crosswind_recommends_a_longer_route_that_avoids_the_wind(load: float) -> None:
    for trip, best in ((DENVER_CHICAGO, 1), (CHICAGO_ATLANTA, 2)):
        recommendation = result(trip, Scenario.CROSSWIND, load)
        assert recommendation.outcome is Outcome.RECOMMENDED
        assert recommendation.best_index == best


@each_trip
def test_heavy_snow_shows_every_level_and_recommends_the_slowest_route(trip: DemoTrip) -> None:
    risks = simulate(trip, Scenario.HEAVY_SNOW)
    assert all(risks[0].miles_by_level[level] >= 50 for level in RiskLevel)
    recommendation = recommend(risks)
    assert recommendation.outcome is Outcome.RECOMMENDED
    assert recommendation.ranking == (2, 1, 0)


@each_trip
@pytest.mark.parametrize("spacing", [10, 25, 50])
def test_closed_blocks_every_route_so_one_is_only_least_bad(trip: DemoTrip, spacing: int) -> None:
    risks = simulate(trip, Scenario.CLOSED, load=32_000, spacing=spacing)
    assert all(risk.miles_by_level[NO_TRAVEL] >= 25 for risk in risks)
    recommendation = recommend(risks)
    assert recommendation.outcome is Outcome.LEAST_BAD
    # Whatever the spacing, so that the choice does not hang on where Checkpoints fall.
    assert recommendation.best_index == 2
