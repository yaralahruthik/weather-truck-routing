"""What a Trip needs from a source of forecasts."""

from collections.abc import Iterable, Mapping
from datetime import datetime
from typing import Protocol

from truck_routing.features.risk.domain import Weather
from truck_routing.features.weather.sampling import GridPlace


class Forecast(Protocol):
    def at(self, when: datetime) -> Weather | None: ...


class ForecastSource(Protocol):
    async def forecasts(
        self, places: Iterable[GridPlace], departure: datetime
    ) -> Mapping[GridPlace, Forecast]:
        """Leaves out any place whose forecast is unavailable."""
        ...
