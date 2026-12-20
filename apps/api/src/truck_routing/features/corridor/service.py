"""The weather around the Routes of a Trip, hour by hour."""

from collections.abc import Sequence
from datetime import datetime, timedelta

from truck_routing.features.risk.domain import Weather
from truck_routing.features.simulation.domain import SimulatedWeather
from truck_routing.features.weather.forecast import ForecastSource
from truck_routing.features.weather.sampling import GridPlace

FORECAST_HOURS = 48


async def forecast_corridor(
    places: Sequence[GridPlace], departure: datetime, weather: ForecastSource | SimulatedWeather
) -> list[list[Weather | None]]:
    """The weather at each place, for every Forecast Hour from 0 to 48: one list per hour."""
    moments = [departure + timedelta(hours=hour) for hour in range(FORECAST_HOURS + 1)]
    if isinstance(weather, SimulatedWeather):
        return [[weather.at(p.lat, p.lon, when) for p in places] for when in moments]
    forecasts = await weather.forecasts(places, departure)
    return [[forecasts[p].at(when) if p in forecasts else None for p in places] for when in moments]
