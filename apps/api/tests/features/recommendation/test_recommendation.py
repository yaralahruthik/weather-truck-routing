from datetime import UTC, datetime, timedelta

import pytest

from truck_routing.features.recommendation.domain import (
    Criterion,
    Outcome,
    RouteRisk,
    assess_route,
    recommend,
)
from truck_routing.features.risk.domain import RiskLevel, Weather
from truck_routing.features.routes.domain import Route, RoutePoint, place_checkpoints

LOW, MODERATE, HIGH, SEVERE, NO_TRAVEL = RiskLevel
DEPARTURE = datetime(2026, 12, 21, 14, tzinfo=UTC)
WIND_FOR = {LOW: 10, MODERATE: 30, HIGH: 40, SEVERE: 50, NO_TRAVEL: 60}


def route_risk(*levels: RiskLevel | None, hours: float = 10, load: float = 10_000) -> RouteRisk:
    """A Route with a Checkpoint every 10 miles, so the two ends count 5 miles each."""
    miles = 10 * (len(levels) - 1)
    route = Route((RoutePoint(40, -100, 0, 0), RoutePoint(41, -100, miles, hours * 3600)))
    weather = [None if level is None else Weather(WIND_FOR[level], 0, 0) for level in levels]
    return assess_route(place_checkpoints(route, 10, DEPARTURE), weather, load)


def test_miles_are_counted_per_level() -> None:
    result = route_risk(LOW, HIGH, HIGH, SEVERE)
    assert result.miles_by_level == {LOW: 5, MODERATE: 0, HIGH: 20, SEVERE: 5, NO_TRAVEL: 0}


def test_average_risk_is_weighted_by_miles_not_checkpoints() -> None:
    # (5*0 + 10*2 + 5*3) / 20 = 1.75, where a plain mean would be 1.67.
    assert route_risk(LOW, HIGH, SEVERE).average_risk == pytest.approx(1.75)


def test_travel_time_runs_from_origin_to_destination() -> None:
    assert route_risk(LOW, LOW, hours=3).travel_time == timedelta(hours=3)


def test_unknown_miles_are_kept_apart_and_leave_no_average() -> None:
    result = route_risk(LOW, None, LOW)
    assert result.unknown_miles == 10
    assert result.miles_by_level[LOW] == 10
    assert result.average_risk is None


def test_every_checkpoint_needs_a_weather_entry() -> None:
    route = Route((RoutePoint(40, -100, 0, 0), RoutePoint(41, -100, 20, 3600)))
    with pytest.raises(ValueError, match="weather"):
        assess_route(place_checkpoints(route, 10, DEPARTURE), [None], 10_000)


@pytest.mark.parametrize(
    ("winner", "loser", "criterion"),
    [
        (
            route_risk(SEVERE, SEVERE, SEVERE, hours=20),
            route_risk(LOW, LOW, NO_TRAVEL),
            Criterion.NO_TRAVEL_MILES,
        ),
        (
            route_risk(HIGH, HIGH, HIGH, hours=20),
            route_risk(LOW, LOW, SEVERE),
            Criterion.SEVERE_MILES,
        ),
        (
            route_risk(MODERATE, MODERATE, MODERATE, hours=20),
            route_risk(LOW, LOW, HIGH),
            Criterion.HIGH_MILES,
        ),
        (
            route_risk(LOW, LOW, MODERATE, hours=20),
            route_risk(LOW, MODERATE, LOW),
            Criterion.AVERAGE_RISK,
        ),
        (
            route_risk(LOW, HIGH, LOW, hours=9),
            route_risk(LOW, HIGH, LOW, hours=10),
            Criterion.TRAVEL_TIME,
        ),
    ],
)
def test_criteria_apply_in_order(winner: RouteRisk, loser: RouteRisk, criterion: Criterion) -> None:
    for routes, winning_index in (([winner, loser], 0), ([loser, winner], 1)):
        result = recommend(routes)
        assert result.outcome is Outcome.RECOMMENDED
        assert result.best_index == winning_index
        assert result.decided_by is criterion


def test_a_heavier_load_cannot_make_a_dangerous_route_look_better() -> None:
    # Over 30,000 lb the windy route's Severe miles become No Travel miles.
    windy = route_risk(LOW, SEVERE, LOW, load=30_001)
    gusty_but_open = route_risk(SEVERE, LOW, LOW, hours=12)
    assert windy.miles_by_level[SEVERE] == 0
    assert recommend([windy, gusty_but_open]).best_index == 1


def test_all_routes_are_ranked() -> None:
    result = recommend([route_risk(LOW, SEVERE), route_risk(LOW, LOW), route_risk(LOW, HIGH)])
    assert result.ranking == (1, 2, 0)


def test_when_every_route_has_no_travel_miles_the_best_is_only_least_bad() -> None:
    result = recommend([route_risk(NO_TRAVEL, NO_TRAVEL), route_risk(LOW, NO_TRAVEL)])
    assert result.outcome is Outcome.LEAST_BAD
    assert result.best_index == 1


def blocked(no_travel: float, severe: float, average_risk: float, hours: float = 10) -> RouteRisk:
    return RouteRisk(
        assessments=(),
        miles_by_level={LOW: 300, MODERATE: 0, HIGH: 0, SEVERE: severe, NO_TRAVEL: no_travel},
        unknown_miles=0,
        average_risk=average_risk,
        travel_time=timedelta(hours=hours),
    )


def test_when_every_route_is_blocked_the_lowest_average_risk_is_least_bad() -> None:
    # A sliver fewer No Travel miles must not hide hundreds of Severe miles.
    result = recommend(
        [blocked(87.7, 225, 1.58), blocked(87.8, 150, 1.49), blocked(98, 0, 1.05, hours=12)]
    )
    assert result.outcome is Outcome.LEAST_BAD
    assert result.ranking == (2, 1, 0)
    assert result.decided_by is Criterion.AVERAGE_RISK


def test_when_every_route_is_blocked_time_settles_an_equal_average_risk() -> None:
    # The difference is only floating-point noise.
    result = recommend([blocked(10, 0, 0.3, hours=5), blocked(20, 0, 0.1 + 0.2, hours=4)])
    assert result.best_index == 1
    assert result.decided_by is Criterion.TRAVEL_TIME


def test_one_open_route_wins_even_with_a_higher_average_risk() -> None:
    result = recommend([blocked(5, 0, 0.1), blocked(0, 300, 1.5), blocked(5, 0, 0.1)])
    assert result.outcome is Outcome.RECOMMENDED
    assert result.best_index == 1
    assert result.decided_by is Criterion.NO_TRAVEL_MILES


def test_any_unknown_checkpoint_withholds_the_recommendation() -> None:
    result = recommend([route_risk(LOW, LOW), route_risk(LOW, None)])
    assert result.outcome is Outcome.WITHHELD
    assert result.best_index is None
    assert result.ranking == ()
    assert result.decided_by is None


def test_rounding_noise_does_not_decide_a_tie() -> None:
    # 0.1 + 0.2 miles is not exactly 0.3 in floating point; the faster route must win.
    def risk(high_miles: float, hours: float) -> RouteRisk:
        return RouteRisk(
            assessments=(),
            miles_by_level={LOW: 10, MODERATE: 0, HIGH: high_miles, SEVERE: 0, NO_TRAVEL: 0},
            unknown_miles=0,
            average_risk=high_miles,
            travel_time=timedelta(hours=hours),
        )

    result = recommend([risk(0.3, hours=5), risk(0.1 + 0.2, hours=4)])
    assert result.best_index == 1
    assert result.decided_by is Criterion.TRAVEL_TIME


def test_a_complete_tie_keeps_the_given_order_and_names_no_criterion() -> None:
    result = recommend([route_risk(LOW, LOW), route_risk(LOW, LOW)])
    assert result.ranking == (0, 1)
    assert result.decided_by is None


def test_a_single_route_has_no_deciding_criterion() -> None:
    result = recommend([route_risk(LOW, LOW)])
    assert (result.outcome, result.best_index) == (Outcome.RECOMMENDED, 0)
    assert result.decided_by is None


def test_there_must_be_a_route() -> None:
    with pytest.raises(ValueError, match="route"):
        recommend([])
