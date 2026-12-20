"""A Route, and the Checkpoints placed along it."""

import math
from bisect import bisect_right
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from itertools import pairwise

CHECKPOINT_SPACINGS = (10, 25, 50)
_SAME_PLACE_MILES = 1e-6


class NoRouteError(Exception):
    """There is no truck route between the places."""


@dataclass(frozen=True, slots=True)
class RoutePoint:
    lat: float
    lon: float
    miles: float
    """Distance from the origin along the Route."""
    seconds: float
    """Driving time from the origin along the Route."""


@dataclass(frozen=True, slots=True)
class Route:
    """Points in driving order. Miles and seconds start at 0 and never decrease."""

    points: tuple[RoutePoint, ...]

    def __post_init__(self) -> None:
        points = self.points
        if len(points) < 2:
            raise ValueError("a route needs at least two points")
        if not all(math.isfinite(v) for p in points for v in (p.lat, p.lon, p.miles, p.seconds)):
            raise ValueError("every value in a route must be finite")
        if points[0].miles != 0 or points[0].seconds != 0:
            raise ValueError("a route must start at 0 miles and 0 seconds")
        if any(b.miles < a.miles or b.seconds < a.seconds for a, b in pairwise(points)):
            raise ValueError("miles and seconds must not decrease along a route")
        if points[-1].miles == 0:
            raise ValueError("a route must have a length")

    @property
    def miles(self) -> float:
        return self.points[-1].miles

    @property
    def seconds(self) -> float:
        return self.points[-1].seconds

    def at(self, miles: float) -> RoutePoint:
        """The point this far along, interpolated between its neighbours."""
        after = bisect_right(self.points, miles, key=lambda p: p.miles)
        if after == len(self.points):
            return self.points[-1]
        a, b = self.points[max(after - 1, 0)], self.points[after]
        share = (miles - a.miles) / (b.miles - a.miles)
        return RoutePoint(
            lat=a.lat + (b.lat - a.lat) * share,
            lon=a.lon + (b.lon - a.lon) * share,
            miles=miles,
            seconds=a.seconds + (b.seconds - a.seconds) * share,
        )


@dataclass(frozen=True, slots=True)
class Checkpoint:
    lat: float
    lon: float
    miles_from_start: float
    eta: datetime
    """In UTC."""
    checkpoint_miles: float
    """The miles of the Route that take this Checkpoint's Risk Level."""


def place_checkpoints(
    route: Route, spacing_miles: int, departure: datetime
) -> tuple[Checkpoint, ...]:
    """Checkpoints from origin to destination. Their Checkpoint Miles sum to the Route's miles."""
    if spacing_miles not in CHECKPOINT_SPACINGS:
        raise ValueError(f"spacing must be one of {CHECKPOINT_SPACINGS}, got {spacing_miles}")
    if departure.utcoffset() is None:
        raise ValueError("departure needs a time zone")
    # Adding hours to a local time ignores daylight saving changes, so work in UTC.
    start = departure.astimezone(UTC)

    stops = [0.0]
    while stops[-1] + spacing_miles < route.miles - _SAME_PLACE_MILES:
        stops.append(stops[-1] + spacing_miles)
    stops.append(route.miles)

    edges = [0.0, *((a + b) / 2 for a, b in pairwise(stops)), route.miles]
    checkpoints = []
    for miles, (near_edge, far_edge) in zip(stops, pairwise(edges), strict=True):
        point = route.at(miles)
        checkpoints.append(
            Checkpoint(
                lat=point.lat,
                lon=point.lon,
                miles_from_start=miles,
                eta=start + timedelta(seconds=point.seconds),
                checkpoint_miles=far_edge - near_edge,
            )
        )
    return tuple(checkpoints)
