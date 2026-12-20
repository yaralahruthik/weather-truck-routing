"""The live forecast, as the endpoints use it."""

from datetime import datetime, timedelta

import httpx

from truck_routing.features.risk.domain import Weather
from truck_routing.features.weather import open_meteo
from truck_routing.features.weather.open_meteo import OpenMeteo
from truck_routing.platform.responses import invalid
from truck_routing.platform.services import Services

LATEST_DEPARTURE = timedelta(days=open_meteo.FORECAST_DAYS - open_meteo.WINDOW_DAYS)
EARLIEST_DEPARTURE = timedelta(hours=-1)


def live_weather(client: httpx.AsyncClient, current: Services) -> OpenMeteo:
    return OpenMeteo(client, current.cache, current.now, current.weather_budget)


def check_departure(departure: datetime, now: datetime) -> None:
    ahead = departure - now
    if ahead < EARLIEST_DEPARTURE:
        raise invalid("departure", "The departure time has passed.")
    if ahead > LATEST_DEPARTURE:
        raise invalid(
            "departure",
            f"Choose a departure in the next {LATEST_DEPARTURE.days} days. "
            "The forecast does not reach further for the whole trip.",
        )


def rounded(weather: Weather | None, measure: str, digits: int) -> float | None:
    value = getattr(weather, measure, None)
    return None if value is None else round(value, digits)
