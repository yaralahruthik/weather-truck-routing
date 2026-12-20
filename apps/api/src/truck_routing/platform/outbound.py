"""HTTP requests that behave the same on CPython and on Python Workers."""

import sys
from collections.abc import Mapping, Sequence
from typing import Any

import httpx

from truck_routing.platform.providers import Failure, ProviderError

type Params = Mapping[str, str | int | Sequence[str]]

if sys.platform == "emscripten":
    from httpx._transports import jsfetch

    # Pyodide drops User-Agent, because browsers forbid setting it. Workers allow it.
    jsfetch.HEADERS_TO_IGNORE = ()

_HEADERS = {
    "User-Agent": "weather-truck-routing/1.0",
    # Workers do not decode deflate, which httpx also asks for by default.
    "Accept-Encoding": "gzip",
}


def new_client(transport: httpx.AsyncBaseTransport | None = None) -> httpx.AsyncClient:
    """Use one per incoming request: Workers forbid sharing connections between requests."""
    return httpx.AsyncClient(headers=_HEADERS, transport=transport)


async def get(
    client: httpx.AsyncClient, service: str, url: str, params: Params, timeout: float
) -> httpx.Response:
    """Any response except those that mean the service is over quota or broken."""
    try:
        response = await client.get(url, params=params, timeout=timeout)
    except httpx.TimeoutException:
        raise ProviderError(service, Failure.TIMEOUT) from None
    except httpx.HTTPError:
        # `from None` matters: the original error can hold the URL, and so the key.
        raise ProviderError(service, Failure.UNAVAILABLE) from None
    if response.status_code == 429:
        raise ProviderError(service, Failure.QUOTA)
    if response.status_code >= 500 or response.status_code in (401, 403):
        raise ProviderError(service, Failure.UNAVAILABLE)
    return response


def json_body(response: httpx.Response, service: str) -> Any:
    try:
        return response.json()
    except ValueError:
        raise ProviderError(service, Failure.UNAVAILABLE) from None
