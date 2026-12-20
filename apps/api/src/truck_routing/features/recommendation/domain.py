"""Sum up the risk along each Route and choose between the Routes of a Trip."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import timedelta
from enum import StrEnum

from truck_routing.features.risk.domain import RiskAssessment, RiskLevel, Weather, assess
from truck_routing.features.routes.domain import Checkpoint


@dataclass(frozen=True, slots=True)
class RouteRisk:
    assessments: tuple[RiskAssessment, ...]
    """One per Checkpoint, in the same order."""
    miles_by_level: dict[RiskLevel, float]
    """Every Risk Level is present. Unknown miles are not included."""
    unknown_miles: float
    average_risk: float | None
    """None when any Checkpoint is Unknown."""
    travel_time: timedelta

    @property
    def has_unknown(self) -> bool:
        return self.average_risk is None


class Criterion(StrEnum):
    """What the ranking compares, in order of importance."""

    NO_TRAVEL_MILES = "no_travel_miles"
    SEVERE_MILES = "severe_miles"
    HIGH_MILES = "high_miles"
    AVERAGE_RISK = "average_risk"
    TRAVEL_TIME = "travel_time"


class Outcome(StrEnum):
    RECOMMENDED = "recommended"
    LEAST_BAD = "least_bad"
    """Every Route has No Travel miles, so none is recommended."""
    WITHHELD = "withheld"
    """Some weather is Unknown, so the Routes cannot be compared safely."""


@dataclass(frozen=True, slots=True)
class Recommendation:
    """Routes are identified by their index in the list given to `recommend`."""

    outcome: Outcome
    ranking: tuple[int, ...] = ()
    """Best first. Empty when withheld."""
    decided_by: Criterion | None = None
    """The first criterion on which the best Route beat the runner-up, if there is one."""

    @property
    def best_index(self) -> int | None:
        return self.ranking[0] if self.ranking else None


def assess_route(
    checkpoints: Sequence[Checkpoint],
    weather: Sequence[Weather | None],
    load_weight_lb: float,
) -> RouteRisk:
    """Assess each Checkpoint against the weather at the same position in `weather`."""
    if len(checkpoints) != len(weather):
        raise ValueError("there must be one weather entry per checkpoint")

    assessments = tuple(assess(w, load_weight_lb) for w in weather)
    miles_by_level = dict.fromkeys(RiskLevel, 0.0)
    unknown_miles = 0.0
    for checkpoint, assessment in zip(checkpoints, assessments, strict=True):
        if assessment.level is None:
            unknown_miles += checkpoint.checkpoint_miles
        else:
            miles_by_level[assessment.level] += checkpoint.checkpoint_miles

    average_risk = None
    if not any(a.is_unknown for a in assessments):
        total = sum(miles_by_level.values())
        average_risk = sum(level * miles for level, miles in miles_by_level.items()) / total
    return RouteRisk(
        assessments=assessments,
        miles_by_level=miles_by_level,
        unknown_miles=unknown_miles,
        average_risk=average_risk,
        travel_time=checkpoints[-1].eta - checkpoints[0].eta,
    )


def recommend(routes: Sequence[RouteRisk]) -> Recommendation:
    if not routes:
        raise ValueError("there must be at least one route")
    if any(route.has_unknown for route in routes):
        return Recommendation(Outcome.WITHHELD)

    blocked = all(route.miles_by_level[RiskLevel.NO_TRAVEL] > _NOISE for route in routes)
    criteria = _CRITERIA_WHEN_BLOCKED if blocked else tuple(Criterion)

    ranking: list[int] = []
    decided_by = None
    remaining = list(range(len(routes)))
    while remaining:
        best, criterion = _best_of(routes, remaining, criteria)
        if not ranking:
            decided_by = criterion
        ranking.append(best)
        remaining.remove(best)

    return Recommendation(
        outcome=Outcome.LEAST_BAD if blocked else Outcome.RECOMMENDED,
        ranking=tuple(ranking),
        decided_by=decided_by,
    )


# Differences this small come from floating-point sums, not from the Routes themselves.
_NOISE = 1e-6

# When no Route is safe to drive, a mile more or less of No Travel says little, and counting it
# first would hide the danger on the rest of the road.
_CRITERIA_WHEN_BLOCKED = (Criterion.AVERAGE_RISK, Criterion.TRAVEL_TIME)


def _average_risk(route: RouteRisk) -> float:
    assert route.average_risk is not None  # `recommend` has already withheld Unknown routes.
    return route.average_risk


_MEASURES: dict[Criterion, Callable[[RouteRisk], float]] = {
    Criterion.NO_TRAVEL_MILES: lambda r: r.miles_by_level[RiskLevel.NO_TRAVEL],
    Criterion.SEVERE_MILES: lambda r: r.miles_by_level[RiskLevel.SEVERE],
    Criterion.HIGH_MILES: lambda r: r.miles_by_level[RiskLevel.HIGH],
    Criterion.AVERAGE_RISK: _average_risk,
    Criterion.TRAVEL_TIME: lambda r: r.travel_time.total_seconds(),
}


def _best_of(
    routes: Sequence[RouteRisk], indexes: list[int], criteria: Sequence[Criterion]
) -> tuple[int, Criterion | None]:
    """The best Route, and the criterion that eliminated its last rival."""
    contenders = indexes
    for criterion in criteria:
        measure = _MEASURES[criterion]
        lowest = min(measure(routes[i]) for i in contenders)
        tied = [i for i in contenders if measure(routes[i]) <= lowest + _NOISE]
        if len(tied) == 1 and len(contenders) > 1:
            return tied[0], criterion
        contenders = tied
    return contenders[0], None
