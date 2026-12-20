"""Simulated Weather: invented, repeatable weather that stands in for a forecast.

The weather is a pure function of the Trip, the Scenario, the place and the time. Anything
built from the same Trip and Scenario therefore agrees, such as Checkpoints and the heatmap.
"""

import math
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum

from truck_routing.features.risk.domain import Weather


class Scenario(StrEnum):
    CALM = "calm"
    CROSSWIND = "crosswind"
    HEAVY_SNOW = "heavy-snow"
    CLOSED = "closed"


@dataclass(frozen=True, slots=True)
class _Cell:
    """A storm shaped like a bell curve.

    Places and sizes are fractions of the straight line from origin to destination, so a
    Scenario fits a Trip of any length. `along` runs from 0 at the origin to 1 at the
    destination. `across` is positive to the left of the direction of travel.
    """

    peak: float
    along: float
    across: float
    drift_per_hour: float
    size_along: float
    size_across: float

    def strength(self, along: float, across: float, hours: float) -> float:
        centre = self.along + self.drift_per_hour * hours
        distance_squared = ((along - centre) / self.size_along) ** 2 + (
            (across - self.across) / self.size_across
        ) ** 2
        return self.peak * math.exp(-distance_squared / 2)


@dataclass(frozen=True, slots=True)
class _Storms:
    seed: float
    base_wind: float
    wind: tuple[_Cell, ...] = ()
    rain: tuple[_Cell, ...] = ()
    snow: tuple[_Cell, ...] = ()


_SCENARIOS = {
    Scenario.CALM: _Storms(seed=1, base_wind=10),
    Scenario.CROSSWIND: _Storms(
        seed=2, base_wind=12, wind=(_Cell(40, 0.45, 0.06, 0.004, 0.10, 0.10),)
    ),
    Scenario.HEAVY_SNOW: _Storms(
        seed=3,
        base_wind=14,
        snow=(_Cell(2.8, 0.5, 0.06, 0.004, 0.12, 0.10), _Cell(0.8, 0.5, 0, 0, 0.3, 0.3)),
    ),
    # The wind cell stays on the destination, which every Route must reach.
    Scenario.CLOSED: _Storms(
        seed=4,
        base_wind=14,
        wind=(_Cell(50, 1, 0, 0, 0.10, 0.10),),
        rain=(_Cell(0.7, 0.5, 0, 0.004, 0.12, 0.15),),
    ),
}

_GUST_FACTOR = 1.4


class SimulatedWeather:
    def __init__(
        self,
        scenario: Scenario,
        origin: tuple[float, float],
        destination: tuple[float, float],
        departure: datetime,
    ) -> None:
        """Origin and destination are (latitude, longitude)."""
        self._storms = _SCENARIOS[scenario]
        self._departure = _utc(departure)
        self._origin = origin
        # A degree of longitude is shorter than one of latitude away from the equator.
        self._lon_scale = math.cos(math.radians((origin[0] + destination[0]) / 2))
        self._north = destination[0] - origin[0]
        self._east = (destination[1] - origin[1]) * self._lon_scale
        self._length_squared = self._north**2 + self._east**2
        if self._length_squared == 0:
            raise ValueError("origin and destination must differ")

    def at(self, lat: float, lon: float, when: datetime) -> Weather:
        hours = (_utc(when) - self._departure).total_seconds() / 3600
        north = lat - self._origin[0]
        east = (lon - self._origin[1]) * self._lon_scale
        along = (east * self._east + north * self._north) / self._length_squared
        across = (north * self._east - east * self._north) / self._length_squared

        def total(cells: tuple[_Cell, ...]) -> float:
            return sum(cell.strength(along, across, hours) for cell in cells)

        storms = self._storms
        ripple = (
            2
            * math.sin(9 * along + 0.2 * hours + storms.seed)
            * math.cos(7 * across - 0.15 * hours + storms.seed)
        )
        wind = storms.base_wind + ripple + total(storms.wind)
        return Weather(
            wind_mph=wind,
            rain_in_per_hr=total(storms.rain),
            snow_in_per_hr=total(storms.snow),
            gust_mph=wind * _GUST_FACTOR,
        )


def _utc(moment: datetime) -> datetime:
    # Subtracting local times ignores daylight saving changes, so compare in UTC.
    if moment.utcoffset() is None:
        raise ValueError("times need a time zone")
    return moment.astimezone(UTC)
