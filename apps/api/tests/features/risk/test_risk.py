import math

import pytest

from truck_routing.features.risk.domain import Condition, RiskLevel, Weather, assess

LOW, MODERATE, HIGH, SEVERE, NO_TRAVEL = RiskLevel


def weather(
    wind: float = 0, rain: float = 0, snow: float = 0, gust: float | None = None
) -> Weather:
    return Weather(wind_mph=wind, rain_in_per_hr=rain, snow_in_per_hr=snow, gust_mph=gust)


@pytest.mark.parametrize(
    ("wind", "level"),
    [
        (0, LOW),
        (24.9, LOW),
        (25, MODERATE),
        (34.5, MODERATE),
        (35, HIGH),
        (44.9, HIGH),
        (45, SEVERE),
        (54.9, SEVERE),
        (55, NO_TRAVEL),
        (90, NO_TRAVEL),
    ],
)
def test_wind_thresholds_for_a_light_load(wind: float, level: RiskLevel) -> None:
    assert assess(weather(wind=wind), load_weight_lb=10_000).level is level


@pytest.mark.parametrize(
    ("rain", "level"),
    [
        (0.09, LOW),
        (0.10, MODERATE),
        (0.24, MODERATE),
        (0.25, HIGH),
        (0.49, HIGH),
        (0.50, SEVERE),
        (1.00, SEVERE),
        (1.01, NO_TRAVEL),
    ],
)
def test_rain_thresholds(rain: float, level: RiskLevel) -> None:
    assert assess(weather(rain=rain), load_weight_lb=10_000).level is level


@pytest.mark.parametrize(
    ("snow", "level"),
    [
        (0.49, LOW),
        (0.5, MODERATE),
        (0.99, MODERATE),
        (1.0, HIGH),
        (1.99, HIGH),
        (2.0, SEVERE),
        (3.0, SEVERE),
        (3.01, NO_TRAVEL),
    ],
)
def test_snow_thresholds(snow: float, level: RiskLevel) -> None:
    assert assess(weather(snow=snow), load_weight_lb=10_000).level is level


@pytest.mark.parametrize(
    ("wind", "load", "level", "escalated"),
    [
        (34.9, 45_000, MODERATE, False),
        (35, 40_000, HIGH, False),
        (35, 40_001, SEVERE, True),
        (44.9, 40_001, SEVERE, True),
        (45, 30_000, SEVERE, False),
        (45, 30_001, NO_TRAVEL, True),
        (54.9, 30_001, NO_TRAVEL, True),
        (55, 0, NO_TRAVEL, False),
        (55, 45_000, NO_TRAVEL, False),
    ],
)
def test_load_rules_raise_the_wind_level(
    wind: float, load: float, level: RiskLevel, escalated: bool
) -> None:
    result = assess(weather(wind=wind), load_weight_lb=load)
    assert (result.level, result.load_rule_applied) == (level, escalated)


def test_the_worst_condition_sets_the_level_and_is_named() -> None:
    result = assess(weather(wind=30, rain=0.3, snow=2.5), load_weight_lb=10_000)
    assert result.level is SEVERE
    assert result.causes == (Condition.SNOW,)


def test_conditions_tied_at_the_worst_level_are_all_named() -> None:
    result = assess(weather(wind=36, rain=0.3), load_weight_lb=10_000)
    assert result.causes == (Condition.WIND, Condition.RAIN)


def test_low_risk_has_no_cause() -> None:
    assert assess(weather(wind=10), load_weight_lb=10_000).causes == ()


def test_load_rule_is_not_reported_when_another_condition_is_worse() -> None:
    result = assess(weather(wind=36, snow=4), load_weight_lb=45_000)
    assert result.causes == (Condition.SNOW,)
    assert not result.load_rule_applied


def test_gusts_never_affect_the_level() -> None:
    assert assess(weather(wind=10, gust=80), load_weight_lb=45_000).level is LOW


def test_missing_weather_is_unknown_not_low() -> None:
    result = assess(None, load_weight_lb=10_000)
    assert result.level is None
    assert result.is_unknown


@pytest.mark.parametrize("bad", [math.nan, math.inf, -1])
def test_impossible_weather_is_refused(bad: float) -> None:
    with pytest.raises(ValueError, match="wind_mph"):
        weather(wind=bad)


@pytest.mark.parametrize("bad", [math.nan, -1])
def test_impossible_load_weight_is_refused(bad: float) -> None:
    with pytest.raises(ValueError, match="load_weight_lb"):
        assess(weather(), load_weight_lb=bad)
