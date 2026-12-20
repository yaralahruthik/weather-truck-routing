from enum import StrEnum
from typing import Annotated

from pydantic import Field

from truck_routing.features.places.schemas import PlaceSuggestion
from truck_routing.features.places.time_zones import is_in_lower_48
from truck_routing.features.simulation.domain import Scenario
from truck_routing.platform.responses import ApiSchema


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


class WeatherSourceName(StrEnum):
    LIVE = "live"
    SIMULATED = "simulated"


Latitude = Annotated[float, Field(ge=-90, le=90)]
Longitude = Annotated[float, Field(ge=-180, le=180)]


class SimulationContext(ApiSchema):
    """What every request that may use Simulated Weather has in common."""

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

    def check_ends(self) -> None:
        if self.ends is None:
            raise ValueError("Choose an origin and a destination.")
        origin, destination = self.ends
        if not is_in_lower_48(*origin) or not is_in_lower_48(*destination):
            raise ValueError("Both places must be in the 48 connected US states.")
        if max(abs(origin[0] - destination[0]), abs(origin[1] - destination[1])) < 0.01:
            raise ValueError("The origin and the destination must be different places.")
