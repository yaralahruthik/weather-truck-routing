"""Find the time zone of a place in the lower 48 states, without a network call.

`scripts/build-time-zones.py` prepares the table. Its rows are 0.05 degrees of latitude apart,
so a place within about 2 miles of a boundary may get the neighbouring zone.
"""

import json
import math
from functools import cache
from importlib.resources import files
from typing import TypedDict

SOUTH, NORTH, WEST, EAST = 24.3, 49.5, -125.0, -66.9
"""A box around the lower 48 states."""

_NEAR_SHORE_DEGREES = 0.1


class _Table(TypedDict):
    zones: list[str]
    south: float
    rows_per_degree: int
    rows: list[list[float]]


def time_zone_at(lat: float, lon: float) -> str:
    """The IANA name at this place, or at the nearest land east or west of it."""
    return _nearest(lat, lon)[0]


def is_in_lower_48(lat: float, lon: float) -> bool:
    """Whether the place is on land in the lower 48 states, or within a few miles of it."""
    return is_in_bounds(lat, lon) and _nearest(lat, lon)[1] <= _NEAR_SHORE_DEGREES


def is_in_bounds(lat: float, lon: float) -> bool:
    """Whether the place is inside the box around the lower 48 states."""
    return SOUTH <= lat <= NORTH and WEST <= lon <= EAST


def _nearest(lat: float, lon: float) -> tuple[str, float]:
    """The nearest zone on this latitude, and the degrees of longitude to it."""
    table = _table()
    rows = table["rows"]
    index = math.floor((lat - table["south"]) * table["rows_per_degree"])
    row = rows[min(max(index, 0), len(rows) - 1)]
    distance, zone = min(
        (max(west - lon, lon - east, 0.0), zone)
        for west, east, zone in zip(row[::3], row[1::3], row[2::3], strict=True)
    )
    return table["zones"][int(zone)], distance


@cache
def _table() -> _Table:
    """Read on first use, to keep start-up fast."""
    file = files("truck_routing.features.places") / "time-zones.json"
    table: _Table = json.loads(file.read_text(encoding="utf-8"))
    return table
