from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from truck_routing.features.risk.domain import RiskLevel, Weather, assess
from truck_routing.features.simulation.domain import Scenario, SimulatedWeather

LOW, MODERATE, HIGH, SEVERE, NO_TRAVEL = RiskLevel
DENVER = (39.74, -104.99)
CHICAGO = (41.88, -87.63)
DEPARTURE = datetime(2026, 12, 21, 14, tzinfo=UTC)


def simulate(scenario: Scenario, departure: datetime = DEPARTURE) -> SimulatedWeather:
    return SimulatedWeather(scenario, DENVER, CHICAGO, departure)


def corridor(sim: SimulatedWeather) -> Iterator[Weather]:
    """Weather on a grid around the Denver-Chicago line, every 6 hours for 48 hours."""
    for hour in range(0, 49, 6):
        for lat in range(36, 46):
            for lon in range(-106, -86):
                yield sim.at(lat, lon, DEPARTURE + timedelta(hours=hour))


def levels(scenario: Scenario, load: float = 10_000) -> set[RiskLevel | None]:
    return {assess(w, load).level for w in corridor(simulate(scenario))}


@pytest.mark.parametrize("scenario", Scenario)
def test_the_same_trip_place_and_time_always_give_the_same_weather(scenario: Scenario) -> None:
    when = DEPARTURE + timedelta(hours=5)
    assert simulate(scenario).at(41, -96, when) == simulate(scenario).at(41, -96, when)


@pytest.mark.parametrize("scenario", Scenario)
def test_weather_follows_the_departure_time_so_it_never_goes_stale(scenario: Scenario) -> None:
    later = DEPARTURE + timedelta(days=90)
    five_hours = timedelta(hours=5)
    assert simulate(scenario).at(41, -96, DEPARTURE + five_hours) == simulate(scenario, later).at(
        41, -96, later + five_hours
    )


def test_a_daylight_saving_change_does_not_shift_the_weather() -> None:
    # Clocks go forward at 02:00 on 8 March 2026, one hour after this departure.
    chicago = ZoneInfo("America/Chicago")
    departure = datetime(2026, 3, 8, 1, tzinfo=chicago)
    sim = simulate(Scenario.CROSSWIND, departure)
    arrival = departure.astimezone(UTC) + timedelta(hours=6)
    assert sim.at(41, -96, arrival.astimezone(chicago)) == sim.at(41, -96, arrival)


@pytest.mark.parametrize("scenario", Scenario)
def test_weather_changes_smoothly_over_distance_and_time(scenario: Scenario) -> None:
    sim = simulate(scenario)
    for step in range(100):
        lon = -105 + step * 0.17
        here = sim.at(41, lon, DEPARTURE)
        for near in (
            sim.at(41, lon + 0.05, DEPARTURE),
            sim.at(41, lon, DEPARTURE + timedelta(minutes=15)),
        ):
            assert near.wind_mph == pytest.approx(here.wind_mph, abs=2)
            assert near.snow_in_per_hr == pytest.approx(here.snow_in_per_hr, abs=0.2)


def test_gusts_exceed_the_wind() -> None:
    assert all(
        w.gust_mph is not None and w.gust_mph > w.wind_mph
        for w in corridor(simulate(Scenario.CALM))
    )


def test_calm_is_low_everywhere_even_with_a_heavy_load() -> None:
    assert levels(Scenario.CALM, load=45_000) == {LOW}


def test_crosswind_shows_both_load_rules() -> None:
    assert levels(Scenario.CROSSWIND, load=30_000) == {LOW, MODERATE, HIGH, SEVERE}
    assert levels(Scenario.CROSSWIND, load=30_001) == {LOW, MODERATE, HIGH, NO_TRAVEL}
    assert levels(Scenario.CROSSWIND, load=40_001) == {LOW, MODERATE, SEVERE, NO_TRAVEL}


def test_heavy_snow_shows_every_level() -> None:
    assert levels(Scenario.HEAVY_SNOW) == {LOW, MODERATE, HIGH, SEVERE, NO_TRAVEL}


def test_closed_blocks_the_destination_whenever_the_truck_arrives() -> None:
    sim = simulate(Scenario.CLOSED)
    for hour in range(0, 73):
        arrival = sim.at(*CHICAGO, DEPARTURE + timedelta(hours=hour))
        assert assess(arrival, 0).level is NO_TRAVEL


def test_closed_also_shows_rain() -> None:
    halfway = simulate(Scenario.CLOSED).at(40.8, -96.3, DEPARTURE)
    assert 0.50 <= halfway.rain_in_per_hr <= 1.00


def test_origin_and_destination_must_differ() -> None:
    with pytest.raises(ValueError, match="differ"):
        SimulatedWeather(Scenario.CALM, DENVER, DENVER, DEPARTURE)


def test_times_need_a_time_zone() -> None:
    naive = datetime(2026, 12, 21, 14)  # noqa: DTZ001
    with pytest.raises(ValueError, match="time zone"):
        simulate(Scenario.CALM, naive)
    with pytest.raises(ValueError, match="time zone"):
        simulate(Scenario.CALM).at(41, -96, naive)
