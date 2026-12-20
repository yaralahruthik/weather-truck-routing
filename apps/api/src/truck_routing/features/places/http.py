from django.http import HttpRequest, HttpResponse
from ninja import Query, Router

from truck_routing.features.places.geoapify import SERVICE, Geoapify
from truck_routing.features.places.schemas import PlacesQuery, PlaceSuggestion, PlaceSuggestions
from truck_routing.platform import services
from truck_routing.platform.providers import require_key
from truck_routing.platform.rate_limits import check_limit
from truck_routing.platform.responses import ERRORS, json_response

router = Router()


@router.get(
    "/places",
    response={200: PlaceSuggestions, **ERRORS},
    operation_id="suggestPlaces",
    tags=["places"],
    by_alias=True,
)
async def suggest_places(request: HttpRequest, query: Query[PlacesQuery]) -> HttpResponse:
    """Suggest places in the 48 connected US states whose name or address starts like the text."""
    current = services.current()
    await check_limit(request, "places")
    async with current.new_client() as client:
        geoapify = Geoapify(client, require_key(current.geoapify_key, SERVICE), current.cache)
        found = await geoapify.suggest(query.text)
    places = [
        PlaceSuggestion(id=s.id, label=s.label, lat=s.lat, lon=s.lon, time_zone=s.time_zone)
        for s in found
    ]
    return json_response(PlaceSuggestions(places=places), max_age=3600)
