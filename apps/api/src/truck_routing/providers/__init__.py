"""Adapters to the outside services. Each turns a service's answers into this project's terms."""

from enum import StrEnum


class Failure(StrEnum):
    QUOTA = "quota"
    """The service refused because too many requests were made."""
    TIMEOUT = "timeout"
    UNAVAILABLE = "unavailable"


class ProviderError(Exception):
    """An outside service did not give a usable answer.

    The message is safe to show and log. It never holds a URL, because URLs hold API keys.
    """

    def __init__(self, service: str, failure: Failure) -> None:
        super().__init__(f"{service}: {failure}")
        self.service = service
        self.failure = failure


class NoRouteError(Exception):
    """There is no truck route between the places."""
