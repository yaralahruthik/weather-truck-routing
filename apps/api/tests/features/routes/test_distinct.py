from itertools import pairwise

import pytest

from truck_routing.features.routes.distinct import distinct_routes, overlap
from truck_routing.features.routes.domain import Route, RoutePoint

MILES_PER_DEGREE = 69.0


def route_through(*places: tuple[float, float], hours: float = 10) -> Route:
    """A Route along meridians and the equator, where a degree is close to 69 miles."""
    miles = [0.0]
    for (lat_a, lon_a), (lat_b, lon_b) in pairwise(places):
        miles.append(miles[-1] + (abs(lat_b - lat_a) + abs(lon_b - lon_a)) * MILES_PER_DEGREE)
    return Route(
        tuple(
            RoutePoint(lat, lon, m, m / miles[-1] * hours * 3600)
            for (lat, lon), m in zip(places, miles, strict=True)
        )
    )


STRAIGHT = route_through((0, 0), (0, 10))
# Leaves the straight road at 4 degrees and runs one degree north of it to 6 degrees.
DETOUR = route_through((0, 0), (0, 4), (1, 4), (1, 6), (0, 6), (0, 10), hours=11)
# Shares only the first and last degree with the straight road.
NORTHERN = route_through((0, 0), (0, 1), (1, 1), (1, 9), (0, 9), (0, 10), hours=12)
SOUTHERN = route_through((0, 0), (0, 1), (-1, 1), (-1, 9), (0, 9), (0, 10), hours=13)


def test_a_route_fully_overlaps_itself() -> None:
    assert overlap(STRAIGHT, STRAIGHT) == 1


def test_overlap_is_the_share_of_the_candidate_on_the_other_route() -> None:
    assert overlap(DETOUR, STRAIGHT) == pytest.approx(8 / 12, abs=0.01)
    assert overlap(NORTHERN, STRAIGHT) == pytest.approx(2 / 12, abs=0.01)


def test_overlap_does_not_depend_on_where_the_points_fall() -> None:
    same_road = route_through((0, 0), (0, 3.3), (0, 7.1), (0, 10))
    assert overlap(same_road, STRAIGHT) == 1


def test_a_parallel_road_beyond_the_tolerance_does_not_overlap() -> None:
    parallel = route_through((0.02, 0), (0.02, 10))  # about 1.4 miles away
    assert overlap(parallel, STRAIGHT) == 0


def test_a_near_duplicate_is_rejected() -> None:
    near_duplicate = route_through(
        (0, 0), (0, 4), (0.5, 4), (0.5, 5), (0, 5), (0, 10), hours=10.5
    )  # 9 of its 11 degrees are shared
    assert distinct_routes([STRAIGHT, near_duplicate, NORTHERN]) == (STRAIGHT, NORTHERN)


def test_a_route_is_compared_with_every_kept_route_not_just_the_fastest() -> None:
    slower_northern = route_through((0, 0), (0, 1), (1, 1), (1, 9), (0, 9), (0, 10), hours=12.5)
    assert distinct_routes([STRAIGHT, NORTHERN, slower_northern]) == (STRAIGHT, NORTHERN)


def test_a_route_over_1_4_times_the_fastest_is_rejected() -> None:
    at_limit = route_through((0, 0), (1, 0), (1, 10), (0, 10), hours=14)
    over_limit = route_through((0, 0), (-1, 0), (-1, 10), (0, 10), hours=14.1)
    assert distinct_routes([STRAIGHT, at_limit, over_limit]) == (STRAIGHT, at_limit)


def test_at_most_three_routes_are_kept_fastest_first() -> None:
    far_south = route_through((0, 0), (-2, 0), (-2, 10), (0, 10), hours=13.5)
    result = distinct_routes([far_south, SOUTHERN, NORTHERN, STRAIGHT])
    assert result == (STRAIGHT, NORTHERN, SOUTHERN)


def test_fewer_than_three_is_allowed() -> None:
    assert distinct_routes([STRAIGHT, STRAIGHT]) == (STRAIGHT,)
    assert distinct_routes([]) == ()
