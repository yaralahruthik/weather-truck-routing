from datetime import datetime

from django.http import HttpRequest, HttpResponse
from ninja import Router

from truck_routing.features.places.schemas import PlaceSuggestion
from truck_routing.features.simulation import demo_routes
from truck_routing.features.simulation.domain import Scenario, SimulatedWeather
from truck_routing.features.simulation.schemas import (
    DemoTripId,
    DemoTripOption,
    ScenarioOption,
    SimulationOptions,
    WeatherSourceName,
)
from truck_routing.platform.responses import json_response

router = Router()


@router.get(
    "/simulation",
    response=SimulationOptions,
    operation_id="getSimulationOptions",
    tags=["simulation"],
    by_alias=True,
)
async def get_simulation_options(request: HttpRequest) -> HttpResponse:
    """List the demo trips and the weather scenarios."""
    return json_response(_SIMULATION_OPTIONS, max_age=3600)


def simulated_weather(
    scenario: Scenario | None,
    origin: tuple[float, float],
    destination: tuple[float, float],
    departure: datetime,
) -> SimulatedWeather | None:
    if scenario is None:
        return None
    return SimulatedWeather(scenario, origin, destination, departure)


def weather_source(scenario: Scenario | None) -> WeatherSourceName:
    return WeatherSourceName.SIMULATED if scenario else WeatherSourceName.LIVE


DEMO_TRIPS_BY_ID = {DemoTripId(trip.id): trip for trip in demo_routes.DEMO_TRIPS}


def _place(place: demo_routes.Place) -> PlaceSuggestion:
    return PlaceSuggestion(
        id=place.name, label=place.name, lat=place.lat, lon=place.lon, time_zone=place.time_zone
    )


_SIMULATION_OPTIONS = SimulationOptions(
    demo_trips=[
        DemoTripOption(
            id=id, name=trip.name, origin=_place(trip.origin), destination=_place(trip.destination)
        )
        for id, trip in DEMO_TRIPS_BY_ID.items()
    ],
    scenarios=[
        ScenarioOption(
            id=Scenario.CALM, name="Calm", description="Light wind and no rain or snow."
        ),
        ScenarioOption(
            id=Scenario.CROSSWIND,
            name="Crosswind",
            description="A band of strong wind. Loads over 30,000 and 40,000 lb raise the risk.",
        ),
        ScenarioOption(
            id=Scenario.HEAVY_SNOW,
            name="Heavy snow",
            description="A snowstorm halfway along the trip.",
        ),
        ScenarioOption(
            id=Scenario.CLOSED,
            name="Closed",
            description="Rain on the way and extreme wind at the destination, so that no route "
            "can be recommended.",
        ),
    ],
)
