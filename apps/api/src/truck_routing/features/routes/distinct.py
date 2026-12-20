"""Keep only Routes that give the driver a real choice."""

import math
from collections import defaultdict
from collections.abc import Iterable, Iterator
from itertools import product

from truck_routing.features.routes.domain import Route, RoutePoint

MAX_ROUTES = 3
MAX_OVERLAP = 0.70
MAX_TIME_RATIO = 1.4

_SAME_ROAD_MILES = 0.62  # about 1 km
_ROAD_STEP_MILES = 0.5
_MAX_SAMPLES = 1000
_NEIGHBOURS = tuple(product((-1, 0, 1), repeat=3))
_EARTH_RADIUS_MILES = 3958.8

type _Position = tuple[float, float, float]


def distinct_routes(candidates: Iterable[Route]) -> tuple[Route, ...]:
    """Up to three Routes, fastest first.

    Drops a candidate that takes too long compared with the fastest, or that mostly
    follows a faster Route already kept.
    """
    kept: list[Route] = []
    roads: list[_Road] = []
    for candidate in sorted(candidates, key=lambda route: route.seconds):
        if kept and candidate.seconds > kept[0].seconds * MAX_TIME_RATIO:
            break
        if all(road.share_followed_by(candidate) <= MAX_OVERLAP for road in roads):
            kept.append(candidate)
            if len(kept) == MAX_ROUTES:
                break
            roads.append(_Road(candidate))
    return tuple(kept)


def overlap(candidate: Route, other: Route) -> float:
    """The share of the candidate's miles, from 0 to 1, that follow the other Route's roads."""
    return _Road(other).share_followed_by(candidate)


class _Road:
    """Where a Route runs, indexed so that it is quick to ask whether a place is on it."""

    def __init__(self, route: Route) -> None:
        # Positions are bucketed into cubes as wide as the tolerance, so each lookup only
        # compares against the few positions in the surrounding cubes.
        self._cubes: defaultdict[tuple[int, int, int], list[_Position]] = defaultdict(list)
        for position in _positions_along(route, _ROAD_STEP_MILES):
            self._cubes[_cube(position)].append(position)

    def share_followed_by(self, candidate: Route) -> float:
        # Sampling a long candidate more coarsely costs little accuracy and much less time.
        step = max(_ROAD_STEP_MILES, candidate.miles / _MAX_SAMPLES)
        shared = total = 0
        for position in _positions_along(candidate, step):
            total += 1
            shared += self._has(position)
        return shared / total

    def _has(self, position: _Position) -> bool:
        x, y, z = _cube(position)
        return any(
            math.dist(position, nearby) <= _SAME_ROAD_MILES
            for dx, dy, dz in _NEIGHBOURS
            for nearby in self._cubes.get((x + dx, y + dy, z + dz), ())
        )


def _positions_along(route: Route, step_miles: float) -> Iterator[_Position]:
    """Evenly spaced positions, so that sparse and dense geometry compare equally."""
    steps = max(1, math.ceil(route.miles / step_miles))
    for step in range(steps + 1):
        yield _position(route.at(route.miles * step / steps))


def _position(point: RoutePoint) -> _Position:
    """Miles from the Earth's centre, where nearby straight-line distances match the ground."""
    lat, lon = math.radians(point.lat), math.radians(point.lon)
    return (
        _EARTH_RADIUS_MILES * math.cos(lat) * math.cos(lon),
        _EARTH_RADIUS_MILES * math.cos(lat) * math.sin(lon),
        _EARTH_RADIUS_MILES * math.sin(lat),
    )


def _cube(position: _Position) -> tuple[int, int, int]:
    x, y, z = (math.floor(value / _SAME_ROAD_MILES) for value in position)
    return x, y, z
