from typing import Self

from pydantic import AwareDatetime, Field, model_validator

from truck_routing.features.places.time_zones import is_in_bounds
from truck_routing.features.simulation.domain import Scenario
from truck_routing.features.simulation.schemas import SimulationContext, WeatherSourceName
from truck_routing.features.weather.sampling import MAX_CORRIDOR_PLACES, GridPlace
from truck_routing.platform.responses import ApiSchema


def format_points(places: list[GridPlace]) -> str:
    return ";".join(f"{p.lat},{p.lon}" for p in places)


class CorridorQuery(SimulationContext):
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
            self.check_ends()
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
