"""How every endpoint answers: the shape of its schemas, of its errors, and its headers."""

from enum import StrEnum
from http import HTTPStatus

from django.http import HttpResponse
from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class ApiSchema(BaseModel):
    """Not Ninja's Schema, whose support for Django objects makes large plans slow to build."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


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


ERRORS = {
    422: ApiError,
    429: ApiError,
    502: ApiError,
    503: ApiError,
    504: ApiError,
}


class Problem(Exception):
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


def invalid(field: str | None, message: str) -> Problem:
    return Problem(
        HTTPStatus.UNPROCESSABLE_ENTITY,
        ErrorCode.INVALID_INPUT,
        message,
        [FieldError(field=field, message=message)],
    )


def json_response(body: ApiSchema, status: int = 200, max_age: int = 0) -> HttpResponse:
    """Serialise directly. Going through Ninja would copy large plans several times over."""
    return HttpResponse(
        body.model_dump_json(by_alias=True),
        status=status,
        content_type="application/json",
        headers={"Cache-Control": f"private, max-age={max_age}" if max_age else "no-store"},
    )
