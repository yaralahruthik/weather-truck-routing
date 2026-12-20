"""Turns a Plan into the response that describes it."""

from truck_routing.features.places.time_zones import time_zone_at
from truck_routing.features.recommendation.domain import Recommendation
from truck_routing.features.risk.domain import RiskLevel, Weather
from truck_routing.features.trips.schemas import (
    CheckpointWeather,
    MilesByLevel,
    RiskLevelName,
    TripCheckpoint,
    TripRecommendation,
    TripRoute,
)
from truck_routing.features.trips.service import PlannedRoute
from truck_routing.features.weather.live import rounded


def route_out(index: int, planned: PlannedRoute) -> TripRoute:
    risk = planned.risk
    checkpoints = []
    for checkpoint, weather, assessment in zip(
        planned.checkpoints, planned.weather, risk.assessments, strict=True
    ):
        checkpoints.append(
            TripCheckpoint(
                lat=round(checkpoint.lat, 5),
                lon=round(checkpoint.lon, 5),
                miles_from_start=round(checkpoint.miles_from_start, 1),
                eta=checkpoint.eta.replace(microsecond=0),
                time_zone=time_zone_at(checkpoint.lat, checkpoint.lon),
                checkpoint_miles=round(checkpoint.checkpoint_miles, 2),
                weather=_weather_out(weather),
                risk_level=_level_name(assessment.level),
                causes=list(assessment.causes),
                load_rule_applied=assessment.load_rule_applied,
            )
        )
    miles = {level.name.lower(): round(m, 2) for level, m in risk.miles_by_level.items()}
    return TripRoute(
        id=_route_id(index),
        miles=round(planned.route.miles, 1),
        travel_seconds=round(planned.route.seconds),
        arrival=checkpoints[-1].eta,
        average_risk=None if risk.average_risk is None else round(risk.average_risk, 4),
        miles_by_level=MilesByLevel(**miles, unknown=round(risk.unknown_miles, 2)),
        geometry=[[round(p.lon, 5), round(p.lat, 5)] for p in planned.route.points],
        checkpoints=checkpoints,
    )


def _weather_out(weather: Weather | None) -> CheckpointWeather | None:
    if weather is None:
        return None
    return CheckpointWeather(
        wind_mph=round(weather.wind_mph, 4),
        gust_mph=rounded(weather, "gust_mph", 1),
        rain_in_per_hr=round(weather.rain_in_per_hr, 4),
        snow_in_per_hr=round(weather.snow_in_per_hr, 4),
    )


def _level_name(level: RiskLevel | None) -> RiskLevelName | None:
    return None if level is None else RiskLevelName[level.name]


def recommendation_out(recommendation: Recommendation) -> TripRecommendation:
    best = recommendation.best_index
    return TripRecommendation(
        outcome=recommendation.outcome,
        best_route_id=None if best is None else _route_id(best),
        ranking=[_route_id(i) for i in recommendation.ranking],
        decided_by=recommendation.decided_by,
    )


def _route_id(index: int) -> str:
    return f"route-{index + 1}"
