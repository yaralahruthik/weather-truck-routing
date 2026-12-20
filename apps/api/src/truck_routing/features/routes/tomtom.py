"""Truck routes from TomTom's Routing API, version 1. Nothing here may be stored: see ADR 0002."""

import math
from array import array
from collections.abc import Callable
from datetime import datetime, timedelta
from itertools import pairwise
from typing import Any, NamedTuple

import httpx

from truck_routing.features.routes.distinct import MAX_ROUTES, distinct_routes
from truck_routing.features.routes.domain import NoRouteError, Route, RoutePoint
from truck_routing.features.routes.polyline import (
    decode,
    essential_points,
    miles_along,
    miles_between,
)
from truck_routing.platform.outbound import Params, get, json_body
from truck_routing.platform.providers import Failure, ProviderError

SERVICE = "TomTom"
URL = "https://api.tomtom.com/routing/1/calculateRoute/{places}/json"

SPEED_CAP_MPH = 65
_SPEED_CAP_KMH = 105
# Short trips need more candidates to find three distinct Routes. On a coast-to-coast trip, five
# alternatives took over 30 seconds, and two are enough.
_LONG_TRIP_MILES = 400
_ALTERNATIVES, _ALTERNATIVES_LONG_TRIP = 5, 2
_TIMEOUT_SECONDS = 30
_KG_PER_LB = 0.45359237
_MILES_PER_METRE = 1 / 1609.344
_TOLERANCE_MILES = 0.02  # about 30 m

# A detour passes through a circle beside the middle of the Trip. These are shares of the
# straight-line distance from origin to destination.
_DETOUR_OFFSET = 0.15
_DETOUR_RADIUS = 0.08
_MAX_RADIUS_METRES = 135_000

_NO_ROUTE_CODES = {"NO_ROUTE_FOUND", "MAP_MATCHING_FAILURE"}

type Position = tuple[float, float]


class TomTom:
    def __init__(self, client: httpx.AsyncClient, key: str, now: Callable[[], datetime]) -> None:
        self._client = client
        self._key = key
        self._now = now

    async def routes(
        self,
        origin: Position,
        destination: Position,
        departure: datetime,
        gross_weight_lb: float,
    ) -> tuple[Route, ...]:
        """One to three distinct Routes, fastest first. Makes at most three requests.

        Two Routes, or one, is a valid answer: some Trips have no more real choices.
        """
        is_long = miles_between(*origin, *destination) > _LONG_TRIP_MILES
        alternatives = _ALTERNATIVES_LONG_TRIP if is_long else _ALTERNATIVES
        routes = distinct_routes(
            await self._request([origin, destination], departure, gross_weight_lb, alternatives)
        )
        for side in (1, -1):
            if len(routes) == MAX_ROUTES:
                break
            detour = _detour(origin, destination, side)
            try:
                extra = await self._request(
                    [origin, detour, destination], departure, gross_weight_lb, 0
                )
            except NoRouteError:
                continue
            except ProviderError:
                break  # The routes already found are still good.
            routes = distinct_routes([*routes, *extra])
        return routes

    async def _request(
        self,
        places: list[Position | str],
        departure: datetime,
        gross_weight_lb: float,
        alternatives: int,
    ) -> list[Route]:
        path = ":".join(p if isinstance(p, str) else f"{p[0]:.5f},{p[1]:.5f}" for p in places)
        params: Params = {
            "key": self._key,
            "travelMode": "truck",
            "vehicleCommercial": "true",
            "vehicleWeight": round(gross_weight_lb * _KG_PER_LB),
            "vehicleMaxSpeed": _SPEED_CAP_KMH,
            "routeType": "fastest",
            "traffic": "true",
            "maxAlternatives": alternatives,
            "avoid": ["ferries", "borderCrossings"],
            "routeRepresentation": "encodedPolyline",
            "extendedRouteRepresentation": ["travelTime", "distance"],
        }
        # TomTom refuses times in the past. Without a time it uses the current one.
        if departure > self._now() + timedelta(minutes=1):
            params = {**params, "departAt": departure.isoformat(timespec="seconds")}
        response = await get(
            self._client, SERVICE, URL.format(places=path), params, _TIMEOUT_SECONDS
        )
        body = json_body(response, SERVICE)
        if response.status_code != 200:
            raise _error(body)
        try:
            return [parse_route(route) for route in body["routes"]]
        except KeyError, IndexError, TypeError, ValueError, ZeroDivisionError:
            raise ProviderError(SERVICE, Failure.UNAVAILABLE) from None


def _error(body: Any) -> Exception:
    detail = body.get("detailedError") if isinstance(body, dict) else None
    if isinstance(detail, dict) and detail.get("code") in _NO_ROUTE_CODES:
        return NoRouteError()
    return ProviderError(SERVICE, Failure.UNAVAILABLE)


def parse_route(route: dict[str, Any]) -> Route:
    """A Route from one entry of TomTom's answer.

    TomTom gives exact distance and time at only some points, often miles apart. Between two of
    those, each point gets its share by distance along the road.
    """
    lats, lons = array("d"), array("d")
    for leg in route["legs"]:
        # Neighbouring legs repeat the point where they meet. The indexes below count both.
        leg_lats, leg_lons = decode(leg["encodedPolyline"], leg["encodedPolylinePrecision"])
        lats += leg_lats
        lons += leg_lons

    marks = _progress(route, len(lats))
    kept = essential_points(lats, lons, {mark.point for mark in marks}, _TOLERANCE_MILES)
    along = miles_along(lats, lons)
    points = [RoutePoint(lats[0], lons[0], 0.0, 0.0)]
    remaining = iter(kept[1:])
    for a, b in pairwise(marks):
        # Two marks can sit on one repeated point.
        length = along[b.point] - along[a.point] or 1.0
        for index in remaining:
            share = (along[index] - along[a.point]) / length
            points.append(
                RoutePoint(
                    lats[index],
                    lons[index],
                    b.miles if index == b.point else a.miles + (b.miles - a.miles) * share,
                    b.seconds if index == b.point else a.seconds + (b.seconds - a.seconds) * share,
                )
            )
            if index == b.point:
                break
    return Route(tuple(points))


class _Mark(NamedTuple):
    """A point where TomTom states the distance and time from the origin."""

    point: int
    miles: float
    seconds: float


def _progress(route: dict[str, Any], point_count: int) -> list[_Mark]:
    """The marks from the first point to the last."""
    summary = route["summary"]
    marks = {
        0: (0.0, 0.0),
        point_count - 1: (
            summary["lengthInMeters"] * _MILES_PER_METRE,
            float(summary["travelTimeInSeconds"]),
        ),
    }
    for entry in route.get("progress", ()):
        if 0 < entry["pointIndex"] < point_count - 1:
            marks[entry["pointIndex"]] = (
                entry["distanceInMeters"] * _MILES_PER_METRE,
                float(entry["travelTimeInSeconds"]),
            )
    return [_Mark(index, *marks[index]) for index in sorted(marks)]


def _detour(origin: Position, destination: Position, side: int) -> str:
    """A circle to pass through, to the left (1) or right (-1) of the straight line."""
    lat, lon = (origin[0] + destination[0]) / 2, (origin[1] + destination[1]) / 2
    lon_scale = math.cos(math.radians(lat))
    north = destination[0] - origin[0]
    east = (destination[1] - origin[1]) * lon_scale
    metres = miles_between(*origin, *destination) / _MILES_PER_METRE
    radius = min(round(metres * _DETOUR_RADIUS), _MAX_RADIUS_METRES)
    lat += side * _DETOUR_OFFSET * east
    lon -= side * _DETOUR_OFFSET * north / lon_scale
    return f"circle({lat:.5f},{lon:.5f},{max(radius, 1)})"
