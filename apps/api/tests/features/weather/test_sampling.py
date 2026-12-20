import math
from datetime import UTC, datetime

import pytest

from truck_routing.features.places.time_zones import is_in_bounds
from truck_routing.features.routes.domain import Route, RoutePoint, place_checkpoints
from truck_routing.features.simulation.demo_routes import DEMO_TRIPS, DemoTrip, demo_routes
from truck_routing.features.weather.sampling import (
    CORRIDOR_MILES,
    MAX_CHECKPOINT_PLACES,
    MAX_CORRIDOR_PLACES,
    GridPlace,
    corridor_places,
    snap,
)

DEPARTURE = datetime(2026, 12, 21, 14, tzinfo=UTC)


def straight(lat_a: float, lon_a: float, lat_b: float, lon_b: float, miles: float) -> Route:
    return Route(
        (RoutePoint(lat_a, lon_a, 0, 0), RoutePoint(lat_b, lon_b, miles, miles * 65)),
    )


def checkpoint_positions(routes: tuple[Route, ...], spacing: int) -> list[tuple[float, float]]:
    return [
        (c.lat, c.lon) for route in routes for c in place_checkpoints(route, spacing, DEPARTURE)
    ]


def test_places_snap_to_tenths_when_there_are_few() -> None:
    assert snap([(41.878, -87.63), (41.91, -87.58)], limit=2) == [
        GridPlace(419, -876),
        GridPlace(419, -876),
    ]


def test_the_grid_grows_until_the_limit_is_met() -> None:
    positions = [(40.0, -90 + i / 10) for i in range(40)]
    places = snap(positions, limit=10)
    assert len(places) == 40
    assert len(set(places)) <= 10
    for (lat, lon), place in zip(positions, places, strict=True):
        assert math.dist((lat, lon), (place.lat, place.lon)) <= 0.3


def test_coast_to_coast_at_ten_miles_meets_the_limit() -> None:
    routes = tuple(straight(40.7, -74, 34, -118.2, 2850) for _ in range(3))
    places = snap(checkpoint_positions(routes, 10), MAX_CHECKPOINT_PLACES)
    assert len(set(places)) <= MAX_CHECKPOINT_PLACES


@pytest.mark.parametrize("trip", DEMO_TRIPS, ids=lambda trip: trip.id)
def test_the_corridor_is_covered_on_both_sides(trip: DemoTrip) -> None:
    routes = demo_routes(trip)
    known = snap(checkpoint_positions(routes, 25), MAX_CHECKPOINT_PLACES)
    places = corridor_places(routes, known)
    assert 60 <= len(places) <= MAX_CORRIDOR_PLACES
    assert len(set(places)) == len(places)

    def miles_to_nearest_place(lat: float, lon: float) -> float:
        scale = math.cos(math.radians(lat))
        return min(math.hypot(p.lat - lat, (p.lon - lon) * scale) * 69.1 for p in places)

    for route in routes:
        for step in range(0, int(route.miles), 10):
            point = route.at(step)
            for north in (-CORRIDOR_MILES, 0, CORRIDOR_MILES):
                assert miles_to_nearest_place(point.lat + north / 69.1, point.lon) < 45


@pytest.mark.parametrize(
    "route",
    [
        straight(40.71, -74.01, 24.56, -81.78, 1300),  # New York to Key West
        straight(42.36, -71.06, 44.91, -66.99, 350),  # Boston to Eastport
        straight(40.71, -74.01, 43.37, -124.22, 3000),  # New York to Coos Bay
    ],
)
def test_the_corridor_stays_where_weather_may_be_asked_for(route: Route) -> None:
    known = snap(checkpoint_positions((route,), 10), MAX_CHECKPOINT_PLACES)
    places = corridor_places([route], known)
    assert 40 <= len(places) <= MAX_CORRIDOR_PLACES
    assert all(is_in_bounds(p.lat, p.lon) for p in places)


def test_corridor_places_reuse_known_ones() -> None:
    route = straight(40, -90, 40, -86, 211)
    known = snap(checkpoint_positions((route,), 25), MAX_CHECKPOINT_PLACES)
    assert len(set(known) & set(corridor_places([route], known))) >= len(set(known)) * 0.8


def test_a_short_trip_still_gets_a_useful_corridor() -> None:
    route = straight(40, -90, 40.05, -90.05, 5)
    places = corridor_places([route], snap(checkpoint_positions((route,), 10), 250))
    assert 9 <= len(places) <= MAX_CORRIDOR_PLACES
