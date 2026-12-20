from datetime import UTC, datetime, timedelta
from itertools import pairwise
from zoneinfo import ZoneInfo

import pytest

from truck_routing.features.routes.domain import Checkpoint, Route, RoutePoint, place_checkpoints

DEPARTURE = datetime(2026, 12, 21, 14, tzinfo=UTC)


def straight_route(miles: float, mph: float = 50) -> Route:
    """Due north from 40N, one degree per 100 miles for easy arithmetic."""
    return Route(
        (
            RoutePoint(40, -100, 0, 0),
            RoutePoint(40 + miles / 100, -100, miles, miles / mph * 3600),
        )
    )


def positions(checkpoints: tuple[Checkpoint, ...]) -> list[float]:
    return [c.miles_from_start for c in checkpoints]


def test_origin_and_destination_are_always_checkpoints() -> None:
    result = place_checkpoints(straight_route(60), 25, DEPARTURE)
    assert positions(result) == [0, 25, 50, 60]


def test_an_exact_multiple_of_the_spacing_has_no_duplicate_destination() -> None:
    assert positions(place_checkpoints(straight_route(100), 50, DEPARTURE)) == [0, 50, 100]


def test_rounding_noise_does_not_create_a_duplicate_destination() -> None:
    assert len(place_checkpoints(straight_route(100.0000000001), 50, DEPARTURE)) == 3
    assert len(place_checkpoints(straight_route(99.9999999999), 50, DEPARTURE)) == 3


def test_a_route_shorter_than_the_spacing_has_two_checkpoints() -> None:
    assert positions(place_checkpoints(straight_route(7), 10, DEPARTURE)) == [0, 7]


def test_position_and_eta_are_interpolated_between_route_points() -> None:
    # 50 miles in the first hour, then 50 miles in two hours.
    route = Route(
        (
            RoutePoint(40, -100, 0, 0),
            RoutePoint(41, -100, 50, 3600),
            RoutePoint(41, -102, 100, 3 * 3600),
        )
    )
    quarter, half, three_quarters = place_checkpoints(route, 25, DEPARTURE)[1:4]
    assert quarter.eta == DEPARTURE + timedelta(minutes=30)
    assert half.eta == DEPARTURE + timedelta(hours=1)
    assert three_quarters.eta == DEPARTURE + timedelta(hours=2)
    assert (three_quarters.lat, three_quarters.lon) == (41, -101)


def test_etas_are_elapsed_time_across_a_daylight_saving_change() -> None:
    # Clocks go forward at 02:00 on 8 March 2026, so 01:00 CST + 2 h is 04:00 CDT.
    chicago = ZoneInfo("America/Chicago")
    result = place_checkpoints(straight_route(100), 50, datetime(2026, 3, 8, 1, tzinfo=chicago))
    assert result[-1].eta.astimezone(chicago).hour == 4


def test_checkpoint_miles_reach_halfway_to_each_neighbour() -> None:
    result = place_checkpoints(straight_route(60), 25, DEPARTURE)
    assert [c.checkpoint_miles for c in result] == [12.5, 25, 17.5, 5]


@pytest.mark.parametrize("spacing", [10, 25, 50])
@pytest.mark.parametrize("length", [3.7, 50, 999.3, 2787.4])
def test_checkpoint_miles_cover_the_whole_route(length: float, spacing: int) -> None:
    result = place_checkpoints(straight_route(length), spacing, DEPARTURE)
    assert sum(c.checkpoint_miles for c in result) == pytest.approx(length)
    assert all(a.eta < b.eta for a, b in pairwise(result))


def test_only_the_agreed_spacings_are_allowed() -> None:
    with pytest.raises(ValueError, match="spacing"):
        place_checkpoints(straight_route(60), 20, DEPARTURE)


def test_a_departure_without_a_time_zone_is_refused() -> None:
    with pytest.raises(ValueError, match="time zone"):
        place_checkpoints(straight_route(60), 25, datetime(2026, 12, 21, 14))  # noqa: DTZ001


@pytest.mark.parametrize(
    "points",
    [
        (RoutePoint(40, -100, 0, 0),),
        (RoutePoint(40, -100, 0, 0), RoutePoint(40, -100, 0, 0)),
        (RoutePoint(40, -100, 5, 0), RoutePoint(41, -100, 60, 60)),
        (RoutePoint(40, -100, 0, 0), RoutePoint(41, -100, 60, 60), RoutePoint(42, -100, 50, 90)),
        (RoutePoint(40, -100, 0, 0), RoutePoint(41, -100, 60, 60), RoutePoint(42, -100, 90, 50)),
        (RoutePoint(40, -100, 0, 0), RoutePoint(41, -100, float("nan"), 60)),
    ],
)
def test_a_malformed_route_is_refused(points: tuple[RoutePoint, ...]) -> None:
    with pytest.raises(ValueError, match="route"):
        Route(points)
