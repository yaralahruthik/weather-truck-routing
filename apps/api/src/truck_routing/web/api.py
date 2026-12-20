"""The HTTP API. Every request is a GET, because none changes anything."""

import logging
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from ipaddress import IPv6Address, IPv6Network, ip_address
from zoneinfo import ZoneInfo

from django.http import HttpRequest, HttpResponse
from ninja import NinjaAPI, Query
from ninja.errors import HttpError, ValidationError

from truck_routing import demo_routes
from truck_routing.planning import PlannedRoute, forecast_corridor, plan_trip
from truck_routing.providers import Failure, NoRouteError, ProviderError, open_meteo, tomtom
from truck_routing.providers.geoapify import Geoapify
from truck_routing.providers.open_meteo import OpenMeteo
from truck_routing.providers.tomtom import TomTom
from truck_routing.recommendation import Recommendation
from truck_routing.risk import RiskLevel, Weather
from truck_routing.simulation import Scenario, SimulatedWeather
from truck_routing.time_zones import time_zone_at
from truck_routing.web import services
from truck_routing.web.schemas import (
    ApiError,
    ApiSchema,
    Assumptions,
    CheckpointWeather,
    CorridorQuery,
    CorridorWeather,
    DemoTripId,
    DemoTripOption,
    ErrorCode,
    FieldError,
    Health,
    MilesByLevel,
    PlacesQuery,
    PlaceSuggestion,
    PlaceSuggestions,
    PlanQuery,
    RiskLevelName,
    RouteSourceName,
    ScenarioOption,
    SimulationOptions,
    Sources,
    TripCheckpoint,
    TripPlan,
    TripRecommendation,
    TripRoute,
    WeatherSourceName,
    format_points,
)
from truck_routing.web.signing import is_signed, sign_corridor

logger = logging.getLogger(__name__)

EMPTY_TRUCK_LB = 35_000
LATEST_DEPARTURE = timedelta(days=open_meteo.FORECAST_DAYS - open_meteo.WINDOW_DAYS)
_MAX_TRIP_HOURS = round(open_meteo.MAX_TRIP / timedelta(hours=1))
EARLIEST_DEPARTURE = timedelta(hours=-1)

api = NinjaAPI(
    title="Weather-Aware Truck Routing",
    version="1.0.0",
    description="Compares truck routes for one trip by the weather the truck would meet.",
    docs_url=None,
)

_ERRORS = {
    422: ApiError,
    429: ApiError,
    502: ApiError,
    503: ApiError,
    504: ApiError,
}


class _Problem(Exception):
    def __init__(
        self,
        status: HTTPStatus,
        code: ErrorCode,
        message: str,
        fields: list[FieldError] | None = None,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.error = ApiError(code=code, message=message, fields=fields or [])


def _invalid(field: str | None, message: str) -> _Problem:
    return _Problem(
        HTTPStatus.UNPROCESSABLE_ENTITY,
        ErrorCode.INVALID_INPUT,
        message,
        [FieldError(field=field, message=message)],
    )


# Endpoints


@api.get("/health", response=Health, operation_id="getHealth", tags=["health"], by_alias=True)
async def get_health(request: HttpRequest) -> HttpResponse:
    """Whether the API is running. It does not check the outside services."""
    return _json(Health(ok=True))


@api.get(
    "/places",
    response={200: PlaceSuggestions, **_ERRORS},
    operation_id="suggestPlaces",
    tags=["places"],
    by_alias=True,
)
async def suggest_places(request: HttpRequest, query: Query[PlacesQuery]) -> HttpResponse:
    """Suggest places in the 48 connected US states whose name or address starts like the text."""
    current = services.current()
    await _check_limit(request, "places")
    async with current.new_client() as client:
        geoapify = Geoapify(client, _key(current.geoapify_key, "Geoapify"), current.cache)
        found = await geoapify.suggest(query.text)
    places = [
        PlaceSuggestion(id=s.id, label=s.label, lat=s.lat, lon=s.lon, time_zone=s.time_zone)
        for s in found
    ]
    return _json(PlaceSuggestions(places=places), max_age=3600)


@api.get(
    "/simulation",
    response=SimulationOptions,
    operation_id="getSimulationOptions",
    tags=["simulation"],
    by_alias=True,
)
async def get_simulation_options(request: HttpRequest) -> HttpResponse:
    """List the demo trips and the weather scenarios."""
    return _json(_SIMULATION_OPTIONS, max_age=3600)


@api.get(
    "/trip-plan",
    response={200: TripPlan, **_ERRORS},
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
        trip = _DEMO_TRIPS[query.demo_trip]
        origin = (trip.origin.lat, trip.origin.lon)
        destination = (trip.destination.lat, trip.destination.lon)
    else:
        assert query.ends is not None  # The query has checked this.
        origin, destination = query.ends

    time_zone = time_zone_at(*origin)
    departure = query.departure.replace(tzinfo=ZoneInfo(time_zone))
    if query.demo_trip is None:
        _check_departure(departure, current.now())
    await _check_limit(request, "plan")

    gross_weight_lb = query.load_weight_lb + EMPTY_TRUCK_LB
    async with current.new_client() as client:
        if query.demo_trip is not None:
            routes = demo_routes.demo_routes(_DEMO_TRIPS[query.demo_trip])
        else:
            routes = await TomTom(client, _key(current.tomtom_key, "TomTom"), current.now).routes(
                origin, destination, departure, gross_weight_lb
            )
        if max(route.seconds for route in routes) > open_meteo.MAX_TRIP.total_seconds():
            raise _Problem(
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
            _simulated(query.scenario, origin, destination, departure)
            or OpenMeteo(client, current.cache, current.now, current.weather_budget),
        )
    corridor_points = format_points(plan.corridor)

    is_demo = query.demo_trip is not None
    return _json(
        TripPlan(
            sources=Sources(
                route_source=RouteSourceName.DEMO if is_demo else RouteSourceName.LIVE,
                weather_source=_weather_source(query.scenario),
                scenario=query.scenario,
            ),
            origin_lat=origin[0],
            origin_lon=origin[1],
            destination_lat=destination[0],
            destination_lon=destination[1],
            departure=departure.astimezone(UTC),
            departure_time_zone=time_zone,
            arrival_time_zone=time_zone_at(*destination),
            routes=[_route_out(i, planned) for i, planned in enumerate(plan.routes)],
            recommendation=_recommendation_out(plan.recommendation),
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


@api.get(
    "/corridor-weather",
    response={200: CorridorWeather, **_ERRORS},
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
        _check_departure(departure, current.now())
        if not is_signed(current.signing_key, query.points, departure, query.signature):
            raise _invalid("signature", "Plan the trip again to see the weather around it.")
    elif query.ends is not None:
        simulated = _simulated(query.scenario, *query.ends, departure)
    await _check_limit(request, "corridor")

    places = query.places
    async with current.new_client() as client:
        hours = await forecast_corridor(
            places,
            departure,
            simulated or OpenMeteo(client, current.cache, current.now, current.weather_budget),
        )
    missing = sum(weather is None for hour in hours for weather in hour)
    if missing == len(hours) * len(places):
        raise ProviderError(open_meteo.SERVICE, Failure.UNAVAILABLE)

    def values(measure: str, digits: int) -> list[list[float | None]]:
        return [[_rounded(weather, measure, digits) for weather in hour] for hour in hours]

    return _json(
        CorridorWeather(
            weather_source=_weather_source(query.scenario),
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


# Errors


@api.exception_handler(_Problem)
def _on_problem(request: HttpRequest, problem: _Problem) -> HttpResponse:
    return _json(problem.error, status=problem.status)


@api.exception_handler(ValidationError)
def _on_invalid(request: HttpRequest, error: ValidationError) -> HttpResponse:
    fields = []
    for detail in error.errors:
        # A location looks like ("query", "query", "loadWeightLb"). A rule about several
        # fields at once stops at the model.
        location = detail["loc"][1:]
        names = [str(part) for part in location if part != "query"]
        fields.append(
            FieldError(
                field=names[0] if names else None,
                message=detail["msg"].removeprefix("Value error, "),
            )
        )
    return _on_problem(
        request,
        _Problem(
            HTTPStatus.UNPROCESSABLE_ENTITY,
            ErrorCode.INVALID_INPUT,
            fields[0].message if len(fields) == 1 else "Some of the trip details are not valid.",
            fields,
        ),
    )


@api.exception_handler(NoRouteError)
def _on_no_route(request: HttpRequest, error: NoRouteError) -> HttpResponse:
    return _on_problem(
        request,
        _Problem(
            HTTPStatus.UNPROCESSABLE_ENTITY,
            ErrorCode.NO_ROUTE,
            "No truck route was found between these places.",
        ),
    )


_FAILURES = {
    Failure.QUOTA: (
        HTTPStatus.SERVICE_UNAVAILABLE,
        ErrorCode.PROVIDER_QUOTA,
        "{} is refusing requests because we have made too many. Try again later.",
    ),
    Failure.TIMEOUT: (
        HTTPStatus.GATEWAY_TIMEOUT,
        ErrorCode.PROVIDER_TIMEOUT,
        "{} took too long to answer. Try again.",
    ),
    Failure.UNAVAILABLE: (
        HTTPStatus.BAD_GATEWAY,
        ErrorCode.PROVIDER_UNAVAILABLE,
        "{} is not available right now. Try again later.",
    ),
}


@api.exception_handler(ProviderError)
def _on_provider_error(request: HttpRequest, error: ProviderError) -> HttpResponse:
    logger.warning("Provider failed: %s", error)
    status, code, message = _FAILURES[error.failure]
    return _on_problem(request, _Problem(status, code, message.format(error.service)))


@api.exception_handler(HttpError)
def _on_http_error(request: HttpRequest, error: HttpError) -> HttpResponse:
    return _on_problem(
        request, _Problem(HTTPStatus(error.status_code), ErrorCode.INVALID_INPUT, str(error))
    )


@api.exception_handler(Exception)
def _on_bug(request: HttpRequest, error: Exception) -> HttpResponse:
    logger.error("Unhandled error", exc_info=error)
    return _on_problem(
        request,
        _Problem(
            HTTPStatus.INTERNAL_SERVER_ERROR,
            ErrorCode.INTERNAL,
            "Something went wrong on our side.",
        ),
    )


def not_found(request: HttpRequest, exception: Exception) -> HttpResponse:
    """For paths that no endpoint matches, which Ninja never sees."""
    return _on_problem(
        request,
        _Problem(HTTPStatus.NOT_FOUND, ErrorCode.NOT_FOUND, "There is nothing at this address."),
    )


# Helpers


async def _check_limit(request: HttpRequest, action: str) -> None:
    if not await services.current().limiter.allows(action, _visitor(request)):
        raise _Problem(
            HTTPStatus.TOO_MANY_REQUESTS,
            ErrorCode.TOO_MANY_REQUESTS,
            "You have made too many requests. Wait a minute and try again.",
        )


def _visitor(request: HttpRequest) -> str:
    """The visitor's address. One IPv6 customer controls a whole /64, so that counts as one."""
    text: str = request.headers.get("cf-connecting-ip", "local")
    try:
        address = ip_address(text)
    except ValueError:
        return text
    if isinstance(address, IPv6Address):
        return str(IPv6Network((address, 64), strict=False))
    return text


def _key(key: str | None, service: str) -> str:
    if not key:
        raise ProviderError(service, Failure.UNAVAILABLE)
    return key


def _check_departure(departure: datetime, now: datetime) -> None:
    ahead = departure - now
    if ahead < EARLIEST_DEPARTURE:
        raise _invalid("departure", "The departure time has passed.")
    if ahead > LATEST_DEPARTURE:
        raise _invalid(
            "departure",
            f"Choose a departure in the next {LATEST_DEPARTURE.days} days. "
            "The forecast does not reach further for the whole trip.",
        )


def _simulated(
    scenario: Scenario | None,
    origin: tuple[float, float],
    destination: tuple[float, float],
    departure: datetime,
) -> SimulatedWeather | None:
    if scenario is None:
        return None
    return SimulatedWeather(scenario, origin, destination, departure)


def _weather_source(scenario: Scenario | None) -> WeatherSourceName:
    return WeatherSourceName.SIMULATED if scenario else WeatherSourceName.LIVE


def _rounded(weather: Weather | None, measure: str, digits: int) -> float | None:
    value = getattr(weather, measure, None)
    return None if value is None else round(value, digits)


def _json(body: ApiSchema, status: int = 200, max_age: int = 0) -> HttpResponse:
    """Serialise directly. Going through Ninja would copy large plans several times over."""
    return HttpResponse(
        body.model_dump_json(by_alias=True),
        status=status,
        content_type="application/json",
        headers={"Cache-Control": f"private, max-age={max_age}" if max_age else "no-store"},
    )


def _route_out(index: int, planned: PlannedRoute) -> TripRoute:
    risk = planned.risk
    checkpoints = []
    for checkpoint, weather, assessment in zip(
        planned.checkpoints, planned.weather, risk.assessments, strict=True
    ):
        checkpoints.append(
            TripCheckpoint(
                lat=round(checkpoint.lat, 5),
                lon=round(checkpoint.lon, 5),
                miles_from_start=round(checkpoint.miles_from_start, 1),
                eta=checkpoint.eta.replace(microsecond=0),
                time_zone=time_zone_at(checkpoint.lat, checkpoint.lon),
                checkpoint_miles=round(checkpoint.checkpoint_miles, 2),
                weather=_weather_out(weather),
                risk_level=_level_name(assessment.level),
                causes=list(assessment.causes),
                load_rule_applied=assessment.load_rule_applied,
            )
        )
    miles = {level.name.lower(): round(m, 2) for level, m in risk.miles_by_level.items()}
    return TripRoute(
        id=_route_id(index),
        miles=round(planned.route.miles, 1),
        travel_seconds=round(planned.route.seconds),
        arrival=checkpoints[-1].eta,
        average_risk=None if risk.average_risk is None else round(risk.average_risk, 4),
        miles_by_level=MilesByLevel(**miles, unknown=round(risk.unknown_miles, 2)),
        geometry=[[round(p.lon, 5), round(p.lat, 5)] for p in planned.route.points],
        checkpoints=checkpoints,
    )


def _weather_out(weather: Weather | None) -> CheckpointWeather | None:
    if weather is None:
        return None
    return CheckpointWeather(
        wind_mph=round(weather.wind_mph, 4),
        gust_mph=_rounded(weather, "gust_mph", 1),
        rain_in_per_hr=round(weather.rain_in_per_hr, 4),
        snow_in_per_hr=round(weather.snow_in_per_hr, 4),
    )


def _level_name(level: RiskLevel | None) -> RiskLevelName | None:
    return None if level is None else RiskLevelName[level.name]


def _recommendation_out(recommendation: Recommendation) -> TripRecommendation:
    best = recommendation.best_index
    return TripRecommendation(
        outcome=recommendation.outcome,
        best_route_id=None if best is None else _route_id(best),
        ranking=[_route_id(i) for i in recommendation.ranking],
        decided_by=recommendation.decided_by,
    )


def _route_id(index: int) -> str:
    return f"route-{index + 1}"


_DEMO_TRIPS = {DemoTripId(trip.id): trip for trip in demo_routes.DEMO_TRIPS}


def _place(place: demo_routes.Place) -> PlaceSuggestion:
    return PlaceSuggestion(
        id=place.name, label=place.name, lat=place.lat, lon=place.lon, time_zone=place.time_zone
    )


_SIMULATION_OPTIONS = SimulationOptions(
    demo_trips=[
        DemoTripOption(
            id=id, name=trip.name, origin=_place(trip.origin), destination=_place(trip.destination)
        )
        for id, trip in _DEMO_TRIPS.items()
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
