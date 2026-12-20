import math
from itertools import pairwise

import pytest

from truck_routing.features.routes.polyline import (
    decode,
    essential_points,
    miles_along,
    miles_between,
)


def test_decodes_the_published_example() -> None:
    lats, lons = decode("_p~iF~ps|U_ulLnnqC_mqNvxq`@", 5)
    assert (lats.tolist(), lons.tolist()) == ([38.5, 40.7, 43.252], [-120.2, -120.95, -126.453])


def test_uses_the_given_precision() -> None:
    lats, lons = decode("_p~iF~ps|U", 6)
    assert (lats.tolist(), lons.tolist()) == ([3.85], [-12.02])


def test_a_degree_of_latitude_is_about_69_miles() -> None:
    assert miles_between(40, -90, 41, -90) == pytest.approx(69.1, abs=0.1)
    assert miles_between(60, -90, 60, -89) == pytest.approx(69.1 / 2, abs=0.1)


def test_miles_along_adds_up_the_steps() -> None:
    along = miles_along([40, 41, 41], [-90, -90, -89])
    assert along.tolist()[:2] == [0, pytest.approx(miles_between(40, -90, 41, -90))]
    assert along[2] - along[1] == pytest.approx(miles_between(41, -90, 41, -89))


def test_a_straight_line_keeps_only_its_ends_and_the_points_asked_for() -> None:
    lats = [40 + i / 100 for i in range(50)]
    lons = [-90.0] * 50
    assert essential_points(lats, lons, set(), 0.02) == [0, 49]
    assert essential_points(lats, lons, {20}, 0.02) == [0, 20, 49]


def test_a_corner_is_kept() -> None:
    lats = [40.0, 40.1, 40.2, 40.2, 40.2]
    lons = [-90.0, -90.0, -90.0, -89.9, -89.8]
    assert essential_points(lats, lons, set(), 0.02) == [0, 2, 4]


def test_repeated_points_and_u_turns_are_handled() -> None:
    lats = [40.0, 40.0, 40.1, 40.1, 40.05]
    lons = [-90.0] * 5
    kept = essential_points(lats, lons, set(), 0.02)
    assert kept[0] == 0
    assert kept[-1] == 4
    assert {2, 3} & set(kept)


def test_every_dropped_point_stays_near_the_line() -> None:
    lats = [40 + i / 500 for i in range(1000)]
    lons = [-90 + 0.3 * math.sin(i / 60) + 0.002 * math.sin(i / 3) for i in range(1000)]
    tolerance = 0.05
    kept = essential_points(lats, lons, set(), tolerance)
    assert len(kept) < 500
    scale = math.cos(math.radians(41))
    for a, b in pairwise(kept):
        ax, ay, bx, by = lons[a] * scale, lats[a], lons[b] * scale, lats[b]
        length = math.hypot(bx - ax, by - ay)
        for i in range(a, b):
            off = abs((bx - ax) * (lats[i] - ay) - (by - ay) * (lons[i] * scale - ax)) / length
            assert off * 69.1 <= tolerance * 1.2
