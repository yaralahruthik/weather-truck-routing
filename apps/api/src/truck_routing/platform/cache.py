"""A place to keep answers that may be stored. TomTom's may not: see ADR 0002."""

import time
from collections.abc import Sequence
from typing import Protocol


class Cache(Protocol):
    """Losing an entry, or failing to store one, must never break a request."""

    async def get_many(self, keys: Sequence[str]) -> dict[str, str]:
        """The entries found, by key."""
        ...

    async def put(self, key: str, value: str, seconds_to_live: int) -> None: ...


class MemoryCache:
    """For tests and local development."""

    def __init__(self) -> None:
        self._entries: dict[str, tuple[float, str]] = {}

    async def get_many(self, keys: Sequence[str]) -> dict[str, str]:
        now = time.monotonic()
        return {
            key: self._entries[key][1]
            for key in keys
            if key in self._entries and self._entries[key][0] > now
        }

    async def put(self, key: str, value: str, seconds_to_live: int) -> None:
        self._entries[key] = (time.monotonic() + seconds_to_live, value)
