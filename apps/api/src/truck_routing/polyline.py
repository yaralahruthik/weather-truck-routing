"""Decode a route's shape and keep only the points that matter."""

import math
from collections.abc import Iterator, Sequence

_MILES_PER_DEGREE = 3958.8 * math.pi / 180


def decode(encoded: str, precision: int) -> Iterator[tuple[float, float]]:
    """Latitudes and longitudes from the encoded polyline format."""
    scale = 10.0**precision
    lat = lon = 0
    is_lat = True
    value = shift = 0
    for character in encoded:
        chunk = ord(character) - 63
        value |= (chunk & 0x1F) << shift
        shift += 5
        if chunk < 0x20:
            delta = ~(value >> 1) if value & 1 else value >> 1
            if is_lat:
                lat += delta
            else:
                lon += delta
                yield lat / scale, lon / scale
            is_lat = not is_lat
            value = shift = 0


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
    last = len(lats) - 1
    kept = [0]
    anchor = 0
    heading: float | None = None
    low = high = reach = 0.0
    index = 1
    while index <= last:
        north = lats[index] - lats[anchor]
        east = (lons[index] - lons[anchor]) * math.cos(math.radians(lats[anchor]))
        distance = _MILES_PER_DEGREE * math.hypot(north, east)
        if distance > tolerance_miles:
            direction = math.atan2(north, east)
            slack = math.asin(tolerance_miles / distance)
            if heading is None:
                heading, low, high, reach = direction, -slack, slack, distance
            else:
                turn = math.remainder(direction - heading, math.tau)
                doubles_back = distance < reach - tolerance_miles
                if doubles_back or not low <= turn <= high:
                    # A straight line can no longer follow the road, so bend at the last point.
                    anchor = index - 1
                    kept.append(anchor)
                    heading = None
                    continue
                low, high = max(low, turn - slack), min(high, turn + slack)
                reach = max(reach, distance)
        if index in keep or index == last:
            anchor = index
            kept.append(anchor)
            heading = None
        index += 1
    return kept
