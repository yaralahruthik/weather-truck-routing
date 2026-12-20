"""Decode a route's shape and keep only the points that matter."""

import math
import re
from array import array
from collections.abc import Sequence
from itertools import accumulate
from operator import mul, sub

_MILES_PER_DEGREE = 3958.8 * math.pi / 180


def decode(encoded: str, precision: int) -> tuple[array[float], array[float]]:
    """Latitudes and longitudes from the encoded polyline format.

    A long route has tens of thousands of points, and Python runs slowly on Workers, so this and
    `miles_along` leave the looping to built-in functions. Arrays and iterators keep memory low.
    """
    scale = 10.0**precision
    numbers = map(re.Match.group, _NUMBER.finditer(encoded))
    deltas = array("i", map(_Deltas().__getitem__, numbers))
    lats, lons = accumulate(deltas[::2]), accumulate(deltas[1::2])
    return array("d", (lat / scale for lat in lats)), array("d", (lon / scale for lon in lons))


# Each number ends with the first character whose continuation bit is off.
_NUMBER = re.compile(r"[_-~]*[?-^]")


class _Deltas(dict[str, int]):
    """Decodes each different number once: most are small steps that repeat."""

    def __missing__(self, text: str) -> int:
        value = 0
        for character in reversed(text):
            value = value << 5 | (ord(character) - 63) & 0x1F
        self[text] = delta = ~(value >> 1) if value & 1 else value >> 1
        return delta


def miles_along(lats: Sequence[float], lons: Sequence[float]) -> array[float]:
    """Distance along the line to each point, starting at 0."""
    scales = map(math.cos, map(math.radians, lats))
    norths = map(sub, lats[1:], lats, strict=False)
    easts = map(mul, map(sub, lons[1:], lons, strict=False), scales, strict=False)
    steps = map(_MILES_PER_DEGREE.__mul__, map(math.hypot, norths, easts, strict=False))
    return array("d", accumulate(steps, initial=0.0))


def miles_between(lat_a: float, lon_a: float, lat_b: float, lon_b: float) -> float:
    """Treats the ground as flat, which is accurate over the short gaps in a route."""
    north = lat_b - lat_a
    east = (lon_b - lon_a) * math.cos(math.radians((lat_a + lat_b) / 2))
    return _MILES_PER_DEGREE * math.hypot(north, east)


def essential_points(
    lats: Sequence[float], lons: Sequence[float], keep: set[int], tolerance_miles: float
) -> list[int]:
    """The indexes to keep so that the line stays within the tolerance of every point dropped.

    Keeps the ends and every index in `keep`. One pass: from each kept point it narrows the
    range of directions that still passes near all the points since, and keeps the last point
    that fits.
    """
    cos, radians, hypot, atan2 = math.cos, math.radians, math.hypot, math.atan2
    tolerance = tolerance_miles / _MILES_PER_DEGREE
    last = len(lats) - 1
    lon_scale = cos(radians(lats[0]))
    kept = [0]
    anchor = 0
    heading: float | None = None
    low = high = reach = 0.0
    index = 1
    while index <= last:
        north = lats[index] - lats[anchor]
        east = (lons[index] - lons[anchor]) * lon_scale
        distance = hypot(north, east)
        if distance > tolerance:
            direction = atan2(north, east)
            slack = tolerance / distance
            if heading is None:
                heading, low, high, reach = direction, -slack, slack, distance
            else:
                turn = math.remainder(direction - heading, math.tau)
                doubles_back = distance < reach - tolerance
                if doubles_back or not low <= turn <= high:
                    # A straight line can no longer follow the road, so bend at the last point.
                    anchor = index - 1
                    kept.append(anchor)
                    heading = None
                    continue
                # Comparing is faster than calling min and max, and this runs for every point.
                if turn - slack > low:
                    low = turn - slack
                if turn + slack < high:
                    high = turn + slack
                if distance > reach:
                    reach = distance
        if index in keep or index == last:
            anchor = index
            kept.append(anchor)
            lon_scale = cos(radians(lats[anchor]))
            heading = None
        index += 1
    return kept
