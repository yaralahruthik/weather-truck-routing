"""Plan a Trip: get its Routes, meet the weather along them, and choose between them."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from truck_routing.features.recommendation.domain import (
    Recommendation,
    RouteRisk,
    assess_route,
    recommend,
)
from truck_routing.features.risk.domain import Weather
from truck_routing.features.routes.domain import Checkpoint, Route, place_checkpoints
from truck_routing.features.simulation.domain import SimulatedWeather
from truck_routing.features.weather.forecast import ForecastSource
from truck_routing.features.weather.sampling import (
    MAX_CHECKPOINT_PLACES,
    GridPlace,
    corridor_places,
    snap,
)


@dataclass(frozen=True, slots=True)
class PlannedRoute:
    route: Route
    checkpoints: tuple[Checkpoint, ...]
    weather: tuple[Weather | None, ...]
    """One per Checkpoint, in the same order."""
    risk: RouteRisk


@dataclass(frozen=True, slots=True)
class Plan:
    routes: tuple[PlannedRoute, ...]
    recommendation: Recommendation
    corridor: list[GridPlace]


async def plan_trip(
    routes: Sequence[Route],
    departure: datetime,
    spacing_miles: int,
    load_weight_lb: float,
    weather: ForecastSource | SimulatedWeather,
) -> Plan:
    checkpoints = [place_checkpoints(route, spacing_miles, departure) for route in routes]
    every = [c for route_checkpoints in checkpoints for c in route_checkpoints]
    places = snap([(c.lat, c.lon) for c in every], MAX_CHECKPOINT_PLACES)

    readings: list[Weather | None]
    if isinstance(weather, SimulatedWeather):
        readings = [weather.at(c.lat, c.lon, c.eta) for c in every]
    else:
        forecasts = await weather.forecasts(places, departure)
        readings = [
            forecasts[place].at(c.eta) if place in forecasts else None
            for place, c in zip(places, every, strict=True)
        ]

    remaining = iter(readings)
    planned = []
    for route, route_checkpoints in zip(routes, checkpoints, strict=True):
        route_weather = tuple(next(remaining) for _ in route_checkpoints)
        risk = assess_route(route_checkpoints, route_weather, load_weight_lb)
        planned.append(PlannedRoute(route, route_checkpoints, route_weather, risk))
    return Plan(
        routes=tuple(planned),
        recommendation=recommend([p.risk for p in planned]),
        corridor=corridor_places(routes, places),
    )
