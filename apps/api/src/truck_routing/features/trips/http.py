from datetime import UTC, timedelta
from http import HTTPStatus
from zoneinfo import ZoneInfo

from django.http import HttpRequest, HttpResponse
from ninja import Query, Router

from truck_routing.features.corridor.schemas import format_points
from truck_routing.features.corridor.signing import sign_corridor
from truck_routing.features.places.time_zones import time_zone_at
from truck_routing.features.routes import tomtom
from truck_routing.features.routes.tomtom import TomTom
from truck_routing.features.simulation import demo_routes
from truck_routing.features.simulation.http import (
    DEMO_TRIPS_BY_ID,
    simulated_weather,
    weather_source,
)
from truck_routing.features.trips.presenter import recommendation_out, route_out
from truck_routing.features.trips.schemas import (
    Assumptions,
    PlanQuery,
    RouteSourceName,
    Sources,
    TripPlan,
)
from truck_routing.features.trips.service import plan_trip
from truck_routing.features.weather import open_meteo
from truck_routing.features.weather.live import check_departure, live_weather
from truck_routing.platform import services
from truck_routing.platform.providers import require_key
from truck_routing.platform.rate_limits import check_limit
from truck_routing.platform.responses import ERRORS, ErrorCode, Problem, json_response

router = Router()

EMPTY_TRUCK_LB = 35_000
_MAX_TRIP_HOURS = round(open_meteo.MAX_TRIP / timedelta(hours=1))


@router.get(
    "/trip-plan",
    response={200: TripPlan, **ERRORS},
    operation_id="getTripPlan",
    tags=["trips"],
    by_alias=True,
)
async def get_trip_plan(request: HttpRequest, query: Query[PlanQuery]) -> HttpResponse:
    """Plan a trip: Routes, Checkpoints with weather and risk, and a recommendation.

    A live plan asks TomTom for Routes every time, which can take several seconds. Missing
    weather is not an error: those Checkpoints are Unknown and the recommendation is withheld.
    """
    current = services.current()
    if query.demo_trip is not None:
        trip = DEMO_TRIPS_BY_ID[query.demo_trip]
        origin = (trip.origin.lat, trip.origin.lon)
        destination = (trip.destination.lat, trip.destination.lon)
    else:
        assert query.ends is not None  # The query has checked this.
        origin, destination = query.ends

    time_zone = time_zone_at(*origin)
    departure = query.departure.replace(tzinfo=ZoneInfo(time_zone))
    if query.demo_trip is None:
        check_departure(departure, current.now())
    await check_limit(request, "plan")

    gross_weight_lb = query.load_weight_lb + EMPTY_TRUCK_LB
    async with current.new_client() as client:
        if query.demo_trip is not None:
            routes = demo_routes.demo_routes(DEMO_TRIPS_BY_ID[query.demo_trip])
        else:
            key = require_key(current.tomtom_key, tomtom.SERVICE)
            routes = await TomTom(client, key, current.now).routes(
                origin, destination, departure, gross_weight_lb
            )
        if max(route.seconds for route in routes) > open_meteo.MAX_TRIP.total_seconds():
            raise Problem(
                HTTPStatus.UNPROCESSABLE_ENTITY,
                ErrorCode.TRIP_TOO_LONG,
                f"This trip takes more than {_MAX_TRIP_HOURS} hours of driving, "
                "which is too long to plan.",
            )
        plan = await plan_trip(
            routes,
            departure,
            query.spacing_miles,
            query.load_weight_lb,
            simulated_weather(query.scenario, origin, destination, departure)
            or live_weather(client, current),
        )
    corridor_points = format_points(plan.corridor)

    is_demo = query.demo_trip is not None
    return json_response(
        TripPlan(
            sources=Sources(
                route_source=RouteSourceName.DEMO if is_demo else RouteSourceName.LIVE,
                weather_source=weather_source(query.scenario),
                scenario=query.scenario,
            ),
            origin_lat=origin[0],
            origin_lon=origin[1],
            destination_lat=destination[0],
            destination_lon=destination[1],
            departure=departure.astimezone(UTC),
            departure_time_zone=time_zone,
            arrival_time_zone=time_zone_at(*destination),
            routes=[route_out(i, planned) for i, planned in enumerate(plan.routes)],
            recommendation=recommendation_out(plan.recommendation),
            assumptions=Assumptions(
                gross_weight_lb=gross_weight_lb,
                empty_truck_weight_lb=EMPTY_TRUCK_LB,
                speed_mph=demo_routes.SPEED_MPH if is_demo else tomtom.SPEED_CAP_MPH,
                rest_breaks_included=False,
            ),
            corridor_points=corridor_points,
            corridor_signature=None
            if query.scenario
            else sign_corridor(current.signing_key, corridor_points, departure),
        )
    )
