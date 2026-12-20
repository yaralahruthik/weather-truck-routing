"""Classify the weather at one Checkpoint into a Risk Level."""

import math
from dataclasses import dataclass
from enum import IntEnum, StrEnum


class RiskLevel(IntEnum):
    """Ordered by danger. The value is the level's worth in the Average Risk."""

    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4


class Condition(StrEnum):
    WIND = "wind"
    RAIN = "rain"
    SNOW = "snow"


@dataclass(frozen=True, slots=True)
class Weather:
    """Weather at one place and time. Only the gust may be absent.

    If any other reading is missing, use None in place of the whole Weather.
    """

    wind_mph: float
    rain_in_per_hr: float
    snow_in_per_hr: float
    gust_mph: float | None = None

    def __post_init__(self) -> None:
        _require_amount("wind_mph", self.wind_mph)
        _require_amount("rain_in_per_hr", self.rain_in_per_hr)
        _require_amount("snow_in_per_hr", self.snow_in_per_hr)
        if self.gust_mph is not None:
            _require_amount("gust_mph", self.gust_mph)


@dataclass(frozen=True, slots=True)
class RiskAssessment:
    """A level of None means Unknown: the weather was unavailable."""

    level: RiskLevel | None
    causes: tuple[Condition, ...] = ()
    """Every condition at the worst level. Empty for Low and Unknown."""
    load_rule_applied: bool = False
    """True when the Load Weight raised the wind level that set this result."""

    @property
    def is_unknown(self) -> bool:
        return self.level is None


def assess(weather: Weather | None, load_weight_lb: float) -> RiskAssessment:
    _require_amount("load_weight_lb", load_weight_lb)
    if weather is None:
        return RiskAssessment(level=None)

    base_wind = _wind_level(weather.wind_mph)
    wind = _apply_load_rules(base_wind, load_weight_lb)
    levels = {
        Condition.WIND: wind,
        Condition.RAIN: _precipitation_level(weather.rain_in_per_hr, (0.10, 0.25, 0.50, 1.00)),
        Condition.SNOW: _precipitation_level(weather.snow_in_per_hr, (0.5, 1.0, 2.0, 3.0)),
    }
    worst = max(levels.values())
    if worst is RiskLevel.LOW:
        return RiskAssessment(level=worst)
    causes = tuple(condition for condition, level in levels.items() if level is worst)
    return RiskAssessment(
        level=worst,
        causes=causes,
        load_rule_applied=wind is not base_wind and Condition.WIND in causes,
    )


def _wind_level(mph: float) -> RiskLevel:
    if mph < 25:
        return RiskLevel.LOW
    if mph < 35:
        return RiskLevel.MODERATE
    if mph < 45:
        return RiskLevel.HIGH
    if mph < 55:
        return RiskLevel.SEVERE
    return RiskLevel.NO_TRAVEL


def _apply_load_rules(wind: RiskLevel, load_weight_lb: float) -> RiskLevel:
    if wind is RiskLevel.SEVERE and load_weight_lb > 30_000:
        return RiskLevel.NO_TRAVEL
    if wind is RiskLevel.HIGH and load_weight_lb > 40_000:
        return RiskLevel.SEVERE
    return wind


def _precipitation_level(rate: float, limits: tuple[float, float, float, float]) -> RiskLevel:
    moderate, high, severe, severe_max = limits
    if rate < moderate:
        return RiskLevel.LOW
    if rate < high:
        return RiskLevel.MODERATE
    if rate < severe:
        return RiskLevel.HIGH
    # Unlike the other limits, the brief puts this one's exact value in the lower level.
    if rate <= severe_max:
        return RiskLevel.SEVERE
    return RiskLevel.NO_TRAVEL


def _require_amount(name: str, value: float) -> None:
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"{name} must be a finite number of at least 0, got {value}")
