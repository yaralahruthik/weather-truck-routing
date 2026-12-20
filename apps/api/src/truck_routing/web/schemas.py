"""The shapes of requests and responses. They become the OpenAPI document."""

from enum import IntEnum, StrEnum
from typing import Annotated, Self

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    NaiveDatetime,
    model_validator,
)
from pydantic.alias_generators import to_camel
from pydantic.config import JsonDict

from truck_routing.recommendation import Criterion, Outcome
from truck_routing.risk import Condition
from truck_routing.sampling import MAX_CORRIDOR_PLACES, GridPlace
from truck_routing.simulation import Scenario
from truck_routing.time_zones import is_in_bounds, is_in_lower_48

MAX_LOAD_LB = 45_000


class ApiSchema(BaseModel):
    """Not Ninja's Schema, whose support for Django objects makes large plans slow to build."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


# Errors


class ErrorCode(StrEnum):
    INVALID_INPUT = "invalid_input"
    NO_ROUTE = "no_route"
    TRIP_TOO_LONG = "trip_too_long"
    TOO_MANY_REQUESTS = "too_many_requests"
    NOT_FOUND = "not_found"
    PROVIDER_QUOTA = "provider_quota"
    PROVIDER_TIMEOUT = "provider_timeout"
    PROVIDER_UNAVAILABLE = "provider_unavailable"
    INTERNAL = "internal"


class FieldError(ApiSchema):
    field: str | None = Field(description="The query parameter at fault, if it is just one.")
    message: str


class ApiError(ApiSchema):
    code: ErrorCode
    message: str = Field(description="A sentence that can be shown to the driver.")
    fields: list[FieldError] = Field(description="Filled only for `invalid_input`.")


# Places


class PlacesQuery(ApiSchema):
    text: str = Field(min_length=3, max_length=120, examples=["denv"])


class PlaceSuggestion(ApiSchema):
    id: str
    label: str = Field(examples=["Denver, CO"])
    lat: float
    lon: float
    time_zone: str = Field(description="IANA name.", examples=["America/Denver"])


class PlaceSuggestions(ApiSchema):
    places: list[PlaceSuggestion]


# Simulation


class DemoTripId(StrEnum):
    DENVER_CHICAGO = "denver-chicago"
    CHICAGO_ATLANTA = "chicago-atlanta"


class DemoTripOption(ApiSchema):
    id: DemoTripId
    name: str
    origin: PlaceSuggestion
    destination: PlaceSuggestion


class ScenarioOption(ApiSchema):
    id: Scenario
    name: str
    description: str


class SimulationOptions(ApiSchema):
    demo_trips: list[DemoTripOption]
    scenarios: list[ScenarioOption]


# Trip plan

Latitude = Annotated[float, Field(ge=-90, le=90)]
Longitude = Annotated[float, Field(ge=-180, le=180)]


class SpacingMiles(IntEnum):
    TEN = 10
    TWENTY_FIVE = 25
    FIFTY = 50


class _SimulationContext(ApiSchema):
    origin_lat: Latitude | None = None
    origin_lon: Longitude | None = None
    destination_lat: Latitude | None = None
    destination_lon: Longitude | None = None
    scenario: Scenario | None = Field(
        None, description="Use this Simulated Weather. Leave out for the live forecast."
    )

    @property
    def ends(self) -> tuple[tuple[float, float], tuple[float, float]] | None:
        if (
            self.origin_lat is None
            or self.origin_lon is None
            or self.destination_lat is None
            or self.destination_lon is None
        ):
            return None
        return (
            (self.origin_lat, self.origin_lon),
            (self.destination_lat, self.destination_lon),
        )

    def _check_ends(self) -> None:
        if self.ends is None:
            raise ValueError("Choose an origin and a destination.")
        origin, destination = self.ends
        if not is_in_lower_48(*origin) or not is_in_lower_48(*destination):
            raise ValueError("Both places must be in the 48 connected US states.")
        if max(abs(origin[0] - destination[0]), abs(origin[1] - destination[1])) < 0.01:
            raise ValueError("The origin and the destination must be different places.")


def _without_format(schema: JsonDict) -> None:
    schema.pop("format", None)


class PlanQuery(_SimulationContext):
    """Give the four coordinates for live Routes, or `demoTrip` with `scenario` for a demo."""

    demo_trip: DemoTripId | None = Field(
        None,
        description="Use this trip's Demo Routes and ignore the coordinates. Needs `scenario`.",
    )
    departure: NaiveDatetime = Field(
        description="Date and time on the clock at the origin, without an offset.",
        examples=["2026-12-23T08:00"],
        # OpenAPI's date-time format would demand an offset.
        json_schema_extra=_without_format,
    )
    load_weight_lb: float = Field(
        ge=0, le=MAX_LOAD_LB, description="Cargo only, not the truck.", examples=[32000]
    )
    spacing_miles: SpacingMiles = Field(
        SpacingMiles.TWENTY_FIVE, description="Miles between Checkpoints."
    )

    @model_validator(mode="after")
    def _is_complete(self) -> Self:
        if self.demo_trip is None:
            self._check_ends()
        elif self.scenario is None:
            raise ValueError("A demo trip needs a weather scenario.")
        return self


class RouteSourceName(StrEnum):
    LIVE = "live"
    DEMO = "demo"


class WeatherSourceName(StrEnum):
    LIVE = "live"
    SIMULATED = "simulated"


class RiskLevelName(StrEnum):
    LOW = "low"
    MODERATE = "moderate"
    HIGH = "high"
    SEVERE = "severe"
    NO_TRAVEL = "no_travel"


class Sources(ApiSchema):
    """Where the answer came from. Always show it when either source is not live."""

    route_source: RouteSourceName
    weather_source: WeatherSourceName
    scenario: Scenario | None = Field(description="Null when the weather is live.")


class CheckpointWeather(ApiSchema):
    wind_mph: float = Field(description="Sustained wind.")
    gust_mph: float | None = Field(description="For information. It does not affect the risk.")
    rain_in_per_hr: float
    snow_in_per_hr: float = Field(description="Depth of new snow.")


class TripCheckpoint(ApiSchema):
    lat: float
    lon: float
    miles_from_start: float
    eta: AwareDatetime = Field(description="In UTC.")
    time_zone: str = Field(description="IANA name, for showing the ETA in local time.")
    checkpoint_miles: float = Field(description="Miles of the Route that take this risk level.")
    weather: CheckpointWeather | None = Field(description="Null when unavailable.")
    risk_level: RiskLevelName | None = Field(description="Null means Unknown.")
    causes: list[Condition] = Field(
        description="Every condition at the worst level. Empty for Low and Unknown."
    )
    load_rule_applied: bool = Field(
        description="True when the load weight raised the risk level of the wind."
    )


class MilesByLevel(ApiSchema):
    low: float
    moderate: float
    high: float
    severe: float
    no_travel: float
    unknown: float


class TripRoute(ApiSchema):
    id: str = Field(description="Unique in this plan only.", examples=["route-1"])
    miles: float
    travel_seconds: int = Field(description="Continuous driving, with no rest breaks.")
    arrival: AwareDatetime = Field(description="In UTC.")
    average_risk: float | None = Field(
        description="From 0 (all Low) to 4 (all No Travel), weighted by miles. "
        "Null when any Checkpoint is Unknown."
    )
    miles_by_level: MilesByLevel
    geometry: list[list[float]] = Field(
        description="Pairs of longitude and latitude, as in a GeoJSON LineString."
    )
    checkpoints: list[TripCheckpoint]


class TripRecommendation(ApiSchema):
    outcome: Outcome = Field(
        description="`recommended`: `bestRouteId` is the Recommended Route. `least_bad`: every "
        "Route has No Travel miles, so `bestRouteId` is only the Least-Bad Route and needs a "
        "warning. `withheld`: some weather is Unknown, so there is no best Route."
    )
    best_route_id: str | None
    ranking: list[str] = Field(description="Route ids, best first. Empty when withheld.")
    decided_by: Criterion | None = Field(
        description="The first measure on which the best Route beat the next one. Null when "
        "withheld, tied, or there is only one Route."
    )


class Assumptions(ApiSchema):
    """Shown to the driver, because the ETAs and the weather depend on them."""

    gross_weight_lb: float = Field(description="Load weight plus the empty truck.")
    empty_truck_weight_lb: float
    speed_mph: float = Field(
        description="Live Routes: the truck's top speed. Demo Routes: its constant speed."
    )
    rest_breaks_included: bool


class TripPlan(ApiSchema):
    sources: Sources
    origin_lat: float
    origin_lon: float
    destination_lat: float
    destination_lon: float
    departure: AwareDatetime = Field(description="In UTC.")
    departure_time_zone: str = Field(description="IANA name at the origin.")
    arrival_time_zone: str = Field(description="IANA name at the destination.")
    routes: list[TripRoute] = Field(description="One to three, fastest first.")
    recommendation: TripRecommendation
    assumptions: Assumptions
    corridor_points: str = Field(
        description="Pass this unchanged as `points` to the corridor weather request."
    )
    corridor_signature: str | None = Field(
        description="Pass this unchanged as `signature`. Null when the weather is simulated."
    )


# Corridor weather


def format_points(places: list[GridPlace]) -> str:
    return ";".join(f"{p.lat},{p.lon}" for p in places)


class CorridorQuery(_SimulationContext):
    """With `scenario`, also give the trip's coordinates: the simulated storms depend on them."""

    points: str = Field(
        max_length=MAX_CORRIDOR_PLACES * 12,
        description="`corridorPoints` from the trip plan: `lat,lon` pairs joined by `;`.",
        examples=["41.9,-87.6;41.7,-88.1"],
    )
    departure: AwareDatetime = Field(
        description="`departure` from the trip plan, which is in UTC.",
        examples=["2026-12-23T14:00:00Z"],
    )
    signature: str | None = Field(
        None,
        max_length=64,
        description="`corridorSignature` from the trip plan. Live weather needs it.",
    )

    @model_validator(mode="after")
    def _is_complete(self) -> Self:
        if self.scenario is not None:
            self._check_ends()
        self.places  # noqa: B018 - raises if the points are not valid
        return self

    @property
    def places(self) -> list[GridPlace]:
        places = []
        for pair in self.points.split(";"):
            try:
                lat, lon = map(float, pair.split(","))
            except ValueError:
                raise ValueError("Each point must be a latitude and a longitude.") from None
            if not is_in_bounds(lat, lon):
                # Also catches values that are not finite.
                raise ValueError("Every point must be near the 48 connected US states.")
            places.append(GridPlace(round(lat * 10), round(lon * 10)))
        if len(places) > MAX_CORRIDOR_PLACES:
            raise ValueError(f"There can be at most {MAX_CORRIDOR_PLACES} points.")
        return places


HourlyValues = list[list[float | None]]


class CorridorWeather(ApiSchema):
    """Weather for Forecast Hours 0 to 48, for drawing the heatmap in the browser.

    Each measure is indexed as `[forecastHour][point]`. Null means unavailable.
    """

    weather_source: WeatherSourceName
    scenario: Scenario | None = Field(description="Null when the weather is live.")
    departure: AwareDatetime = Field(description="Forecast Hour 0, in UTC.")
    points: list[list[float]] = Field(description="Pairs of longitude and latitude.")
    wind_mph: HourlyValues
    gust_mph: HourlyValues
    rain_in_per_hr: HourlyValues
    snow_in_per_hr: HourlyValues


class Health(ApiSchema):
    ok: bool
