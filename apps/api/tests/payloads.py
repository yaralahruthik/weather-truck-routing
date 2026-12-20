"""Hand-written answers in the shapes that the outside services document.

Nothing here was recorded. TomTom's terms forbid storing its results: see ADR 0002.
"""

import json
import math
from collections.abc import Callable, Sequence
from datetime import datetime, timedelta
from typing import Any

import httpx

type Position = tuple[float, float]
type Handler = Callable[[httpx.Request], httpx.Response]


def encode_polyline(points: Sequence[Position], precision: int = 5) -> str:
    text = []
    last = [0, 0]
    for point in points:
        for axis, value in enumerate(point):
            scaled = round(value * 10**precision)
            delta = scaled - last[axis]
            last[axis] = scaled
            bits = ~(delta << 1) if delta < 0 else delta << 1
            while bits >= 0x20:
                text.append(chr((0x20 | (bits & 0x1F)) + 63))
                bits >>= 5
            text.append(chr(bits + 63))
    return "".join(text)


def tomtom_route(
    points: Sequence[Position], metres: int, seconds: int, marks: Sequence[int] = ()
) -> dict[str, Any]:
    """One leg. `marks` are the point indexes with a progress entry besides the two ends."""
    last = len(points) - 1
    return {
        "summary": {"lengthInMeters": metres, "travelTimeInSeconds": seconds},
        "legs": [
            {
                "summary": {"lengthInMeters": metres, "travelTimeInSeconds": seconds},
                "encodedPolyline": encode_polyline(points),
                "encodedPolylinePrecision": 5,
            }
        ],
        "progress": [
            {
                "pointIndex": i,
                "distanceInMeters": round(metres * i / last),
                "travelTimeInSeconds": round(seconds * i / last),
            }
            for i in (0, *marks, last)
        ],
    }


def arc(a: Position, b: Position, bulge: float, count: int = 60) -> list[Position]:
    """Points from a to b that swing to one side, by a share of the distance between them."""
    north, east = b[0] - a[0], b[1] - a[1]
    return [
        (
            a[0] + north * t + bulge * math.sin(math.pi * t) * east,
            a[1] + east * t - bulge * math.sin(math.pi * t) * north,
        )
        for t in (i / (count - 1) for i in range(count))
    ]


def open_meteo_place(
    start: datetime,
    wind: float | None = 10.0,
    gust: float | None = 15.0,
    rain: float | None = 0.0,
    showers: float | None = 0.0,
    snowfall: float | None = 0.0,
    hours: int = 96,
) -> dict[str, Any]:
    first = int(start.timestamp())
    return {
        "latitude": 40.0,
        "longitude": -90.0,
        "utc_offset_seconds": 0,
        "timezone": "GMT",
        "hourly_units": {
            "time": "unixtime",
            "wind_speed_10m": "mp/h",
            "wind_gusts_10m": "mp/h",
            "rain": "inch",
            "showers": "inch",
            "snowfall": "inch",
        },
        "hourly": {
            "time": [first + 3600 * i for i in range(hours)],
            "wind_speed_10m": [wind] * hours,
            "wind_gusts_10m": [gust] * hours,
            "rain": [rain] * hours,
            "showers": [showers] * hours,
            "snowfall": [snowfall] * hours,
        },
    }


def open_meteo_answer(request: httpx.Request, **values: float | None) -> httpx.Response:
    """The same weather at every place and hour asked for."""
    query = request.url.params
    start = datetime.fromisoformat(query["start_date"] + "T00:00+00:00")
    end = datetime.fromisoformat(query["end_date"] + "T00:00+00:00") + timedelta(days=1)
    hours = round((end - start).total_seconds() / 3600)
    place = open_meteo_place(start, hours=hours, **values)
    count = len(query["latitude"].split(","))
    return httpx.Response(200, text=json.dumps(place if count == 1 else [place] * count))


def geoapify_result(**changes: Any) -> dict[str, Any]:
    return {
        "place_id": "51abc",
        "result_type": "city",
        "city": "Denver",
        "state_code": "CO",
        "country_code": "us",
        "formatted": "Denver, CO, United States of America",
        "lat": 39.7392,
        "lon": -104.9848,
        "timezone": {"name": "America/Denver"},
    } | changes
