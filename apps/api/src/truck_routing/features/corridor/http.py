from datetime import UTC

from django.http import HttpRequest, HttpResponse
from ninja import Query, Router

from truck_routing.features.corridor.schemas import CorridorQuery, CorridorWeather
from truck_routing.features.corridor.service import forecast_corridor
from truck_routing.features.corridor.signing import is_signed
from truck_routing.features.simulation.http import simulated_weather, weather_source
from truck_routing.features.weather import open_meteo
from truck_routing.features.weather.live import check_departure, live_weather, rounded
from truck_routing.platform import services
from truck_routing.platform.providers import Failure, ProviderError
from truck_routing.platform.rate_limits import check_limit
from truck_routing.platform.responses import ERRORS, invalid, json_response

router = Router()


@router.get(
    "/corridor-weather",
    response={200: CorridorWeather, **ERRORS},
    operation_id="getCorridorWeather",
    tags=["trips"],
    by_alias=True,
)
async def get_corridor_weather(request: HttpRequest, query: Query[CorridorQuery]) -> HttpResponse:
    """Hourly weather around the Routes for the 48 hours after departure."""
    current = services.current()
    departure = query.departure.astimezone(UTC)
    simulated = None
    if query.scenario is None:
        check_departure(departure, current.now())
        if not is_signed(current.signing_key, query.points, departure, query.signature):
            raise invalid("signature", "Plan the trip again to see the weather around it.")
    elif query.ends is not None:
        simulated = simulated_weather(query.scenario, *query.ends, departure)
    await check_limit(request, "corridor")

    places = query.places
    async with current.new_client() as client:
        hours = await forecast_corridor(
            places,
            departure,
            simulated or live_weather(client, current),
        )
    missing = sum(weather is None for hour in hours for weather in hour)
    if missing == len(hours) * len(places):
        raise ProviderError(open_meteo.SERVICE, Failure.UNAVAILABLE)

    def values(measure: str, digits: int) -> list[list[float | None]]:
        return [[rounded(weather, measure, digits) for weather in hour] for hour in hours]

    return json_response(
        CorridorWeather(
            weather_source=weather_source(query.scenario),
            scenario=query.scenario,
            departure=departure,
            points=[[p.lon, p.lat] for p in places],
            wind_mph=values("wind_mph", 1),
            gust_mph=values("gust_mph", 1),
            rain_in_per_hr=values("rain_in_per_hr", 3),
            snow_in_per_hr=values("snow_in_per_hr", 3),
        ),
        max_age=0 if missing else 600,
    )
