from enum import IntEnum, StrEnum
from typing import Self

from pydantic import AwareDatetime, Field, NaiveDatetime, model_validator
from pydantic.config import JsonDict

from truck_routing.features.recommendation.domain import Criterion, Outcome
from truck_routing.features.risk.domain import Condition
from truck_routing.features.simulation.domain import Scenario
from truck_routing.features.simulation.schemas import (
    DemoTripId,
    SimulationContext,
    WeatherSourceName,
)
from truck_routing.platform.responses import ApiSchema

MAX_LOAD_LB = 45_000


class SpacingMiles(IntEnum):
    TEN = 10
    TWENTY_FIVE = 25
    FIFTY = 50


def _without_format(schema: JsonDict) -> None:
    schema.pop("format", None)


class PlanQuery(SimulationContext):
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
            self.check_ends()
        elif self.scenario is None:
            raise ValueError("A demo trip needs a weather scenario.")
        return self


class RouteSourceName(StrEnum):
    LIVE = "live"
    DEMO = "demo"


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
        "Route has No Travel miles, so `bestRouteId` is only the Least-Bad Route, chosen by "
        "average risk and then travel time, and needs a warning. `withheld`: some weather is "
        "Unknown, so there is no best Route."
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
