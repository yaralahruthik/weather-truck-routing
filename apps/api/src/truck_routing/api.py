"""The HTTP API, composed from every feature's endpoints. Every request is a GET, because none
changes anything.
"""

import logging
from http import HTTPStatus

from django.http import HttpRequest, HttpResponse
from ninja import NinjaAPI
from ninja.errors import HttpError, ValidationError

from truck_routing.features.corridor.http import router as corridor
from truck_routing.features.places.http import router as places
from truck_routing.features.routes.domain import NoRouteError
from truck_routing.features.simulation.http import router as simulation
from truck_routing.features.trips.http import router as trips
from truck_routing.platform.providers import Failure, ProviderError
from truck_routing.platform.responses import (
    ApiSchema,
    ErrorCode,
    FieldError,
    Problem,
    json_response,
)

logger = logging.getLogger(__name__)

api = NinjaAPI(
    title="Weather-Aware Truck Routing",
    version="1.0.0",
    description="Compares truck routes for one trip by the weather the truck would meet.",
    docs_url=None,
)


class Health(ApiSchema):
    ok: bool


@api.get("/health", response=Health, operation_id="getHealth", tags=["health"], by_alias=True)
async def get_health(request: HttpRequest) -> HttpResponse:
    """Whether the API is running. It does not check the outside services."""
    return json_response(Health(ok=True))


for router in (places, simulation, trips, corridor):
    api.add_router("", router)


@api.exception_handler(Problem)
def _on_problem(request: HttpRequest, problem: Problem) -> HttpResponse:
    return json_response(problem.error, status=problem.status)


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
        Problem(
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
        Problem(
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
    return _on_problem(request, Problem(status, code, message.format(error.service)))


@api.exception_handler(HttpError)
def _on_http_error(request: HttpRequest, error: HttpError) -> HttpResponse:
    return _on_problem(
        request, Problem(HTTPStatus(error.status_code), ErrorCode.INVALID_INPUT, str(error))
    )


@api.exception_handler(Exception)
def _on_bug(request: HttpRequest, error: Exception) -> HttpResponse:
    logger.error("Unhandled error", exc_info=error)
    return _on_problem(
        request,
        Problem(
            HTTPStatus.INTERNAL_SERVER_ERROR,
            ErrorCode.INTERNAL,
            "Something went wrong on our side.",
        ),
    )


def not_found(request: HttpRequest, exception: Exception) -> HttpResponse:
    """For paths that no endpoint matches, which Ninja never sees."""
    return _on_problem(
        request,
        Problem(HTTPStatus.NOT_FOUND, ErrorCode.NOT_FOUND, "There is nothing at this address."),
    )
