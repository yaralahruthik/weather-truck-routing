"""Choose the places whose forecast is worth asking for.

The weather service counts every place as one call, and limits calls per minute and per day.
So places snap to a grid of tenths of a degree. Nearby Checkpoints then share a forecast, and
different Trips share cached ones.
"""

import math
from collections.abc import Iterable, Sequence
from typing import NamedTuple

from truck_routing.features.places.time_zones import is_in_bounds
from truck_routing.features.routes.domain import Route

MAX_CHECKPOINT_PLACES = 350
MAX_CORRIDOR_PLACES = 120
CORRIDOR_MILES = 25

_MILES_PER_DEGREE = 69.1
_WALK_MILES = 8


class GridPlace(NamedTuple):
    """A place on the grid, in whole tenths of a degree."""

    lat_tenths: int
    lon_tenths: int

    @property
    def lat(self) -> float:
        return self.lat_tenths / 10

    @property
    def lon(self) -> float:
        return self.lon_tenths / 10


def snap(positions: Sequence[tuple[float, float]], limit: int) -> list[GridPlace]:
    """The grid place to use for each position, in the same order.

    Uses the finest spacing, from 0.1 degrees (about 7 miles) up, that needs no more than
    `limit` different places.
    """
    spacing = 1
    while True:
        places = [_nearest(lat, lon, spacing) for lat, lon in positions]
        if len(set(places)) <= limit:
            return places
        spacing += 1


def corridor_places(routes: Iterable[Route], known: Iterable[GridPlace]) -> list[GridPlace]:
    """Places that cover the Corridor evenly, for drawing the weather around the Routes.

    Prefers `known` places, whose forecasts the Checkpoints already use, and adds others to
    either side. The spacing grows with the Trip so that there are never more than
    `MAX_CORRIDOR_PLACES`. Places outside the box around the lower 48 states are left out.
    """
    walks = [route.at(m) for route in routes for m in _steps(route.miles)]
    path = {GridPlace(round(p.lat * 10), round(p.lon * 10)) for p in walks}
    known = list(dict.fromkeys(known))
    spacing = 2
    while True:
        places = _cover(path, known, spacing)
        if len(places) <= MAX_CORRIDOR_PLACES:
            return places
        # The number of places falls with the square of the spacing, so skip hopeless ones.
        spacing = max(spacing + 1, int(spacing * math.sqrt(len(places) / MAX_CORRIDOR_PLACES)))


def _cover(path: set[GridPlace], known: list[GridPlace], spacing: int) -> list[GridPlace]:
    chosen: list[GridPlace] = []
    taken: set[tuple[int, int]] = set()

    def add(place: GridPlace) -> None:
        row, column = place.lat_tenths // spacing, place.lon_tenths // spacing
        if (row, column) in taken or not is_in_bounds(place.lat, place.lon):
            return
        taken.add((row, column))
        chosen.append(place)

    for place in known:
        add(place)

    reach = CORRIDOR_MILES / _MILES_PER_DEGREE * 10 + spacing / 2
    for row, column in sorted(_squares_near(path, spacing, reach)):
        add(GridPlace(row * spacing + spacing // 2, column * spacing + spacing // 2))
    return chosen


def _squares_near(path: set[GridPlace], spacing: int, reach: float) -> set[tuple[int, int]]:
    """The squares whose middle is within reach, in tenths of a degree of latitude, of a path."""
    squares: set[tuple[int, int]] = set()
    for lat, lon in path:
        lon_scale = math.cos(math.radians(lat / 10))
        rows = range(math.floor((lat - reach) / spacing), math.floor((lat + reach) / spacing) + 1)
        columns = range(
            math.floor((lon - reach / lon_scale) / spacing),
            math.floor((lon + reach / lon_scale) / spacing) + 1,
        )
        for row in rows:
            north = row * spacing + spacing // 2 - lat
            for column in columns:
                if (row, column) in squares:
                    continue
                east = (column * spacing + spacing // 2 - lon) * lon_scale
                if north * north + east * east <= reach * reach:
                    squares.add((row, column))
    return squares


def _steps(miles: float) -> list[float]:
    count = max(1, math.ceil(miles / _WALK_MILES))
    return [miles * step / count for step in range(count + 1)]


def _nearest(lat: float, lon: float, spacing: int) -> GridPlace:
    step = spacing / 10
    return GridPlace(round(lat / step) * spacing, round(lon / step) * spacing)
