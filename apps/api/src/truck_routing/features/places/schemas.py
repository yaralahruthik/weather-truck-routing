from pydantic import Field

from truck_routing.platform.responses import ApiSchema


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
