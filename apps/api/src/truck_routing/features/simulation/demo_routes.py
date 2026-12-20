"""Demo Routes: real US highway geometry, prepared in advance for use with Simulated Weather.

They are illustrative and not for navigation. The geometry comes from public-domain Census
data, which `scripts/build-demo-routes.py` turns into `demo-routes.json`.
"""

import json
import math
from dataclasses import dataclass
from functools import cache
from importlib.resources import files
from itertools import pairwise

from truck_routing.features.routes.domain import Route, RoutePoint

SPEED_MPH = 55
_EARTH_RADIUS_MILES = 3958.8

type _Position = tuple[float, float]


@dataclass(frozen=True, slots=True)
class Place:
    name: str
    lat: float
    lon: float
    time_zone: str
    """An IANA name."""


@dataclass(frozen=True, slots=True)
class DemoTrip:
    id: str
    name: str
    origin: Place
    destination: Place


_DENVER = Place("Denver, CO", 39.7392, -104.9903, "America/Denver")
_CHICAGO = Place("Chicago, IL", 41.8781, -87.6298, "America/Chicago")
_ATLANTA = Place("Atlanta, GA", 33.7490, -84.3880, "America/New_York")

DEMO_TRIPS = (
    DemoTrip("denver-chicago", "Denver to Chicago", _DENVER, _CHICAGO),
    DemoTrip("chicago-atlanta", "Chicago to Atlanta", _CHICAGO, _ATLANTA),
)


@cache
def demo_routes(trip: DemoTrip) -> tuple[Route, ...]:
    """The trip's three Demo Routes, fastest first."""
    return tuple(_route(positions) for positions in _geometry()[trip.id])


@cache
def _geometry() -> dict[str, list[list[_Position]]]:
    """Latitudes and longitudes by trip. Read on first use, to keep start-up fast."""
    file = files("truck_routing.features.simulation") / "demo-routes.json"
    text = file.read_text(encoding="utf-8")
    trips: dict[str, list[list[_Position]]] = json.loads(text)["trips"]
    return trips


def _route(positions: list[_Position]) -> Route:
    miles = [0.0]
    for a, b in pairwise(positions):
        miles.append(miles[-1] + _miles_between(a, b))
    return Route(
        tuple(
            RoutePoint(lat, lon, m, m / SPEED_MPH * 3600)
            for (lat, lon), m in zip(positions, miles, strict=True)
        )
    )


def _miles_between(a: _Position, b: _Position) -> float:
    """Treats the ground as flat, which is accurate enough between neighbouring points."""
    north = math.radians(b[0] - a[0])
    east = math.radians(b[1] - a[1]) * math.cos(math.radians((a[0] + b[0]) / 2))
    return _EARTH_RADIUS_MILES * math.hypot(north, east)
