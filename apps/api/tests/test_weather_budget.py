import asyncio
from datetime import UTC, datetime

from truck_routing.providers.weather_budget import PLACES_PER_DAY, SharedBudget

NOW = datetime(2026, 12, 20, 12, tzinfo=UTC)


class Ledger:
    def __init__(self, used: int = 0) -> None:
        self.days = {"20261220": used}

    async def used(self, day: str) -> int:
        return self.days.get(day, 0)

    async def add(self, day: str, places: int) -> None:
        self.days[day] = self.days.get(day, 0) + places


class Limiter:
    """Allows this many uses."""

    def __init__(self, uses: int) -> None:
        self.left = uses
        self.visitors: set[str] = set()

    async def allows(self, action: str, visitor: str) -> bool:
        self.visitors.add(f"{action}:{visitor}")
        self.left -= 1
        return self.left >= 0


def spend(places: int, ledger: Ledger, limiter: Limiter) -> bool:
    return asyncio.run(SharedBudget(limiter, ledger, lambda: NOW).spend(places))


def test_every_25_places_use_the_shared_limit_once() -> None:
    ledger, limiter = Ledger(), Limiter(3)
    assert spend(51, ledger, limiter)
    assert limiter.left == 0
    assert limiter.visitors == {"weather:everyone"}
    assert not spend(1, ledger, limiter)
    assert ledger.days["20261220"] == 51


def test_the_day_has_a_limit() -> None:
    limiter = Limiter(100)
    assert spend(10, Ledger(PLACES_PER_DAY - 10), limiter)
    assert not spend(11, Ledger(PLACES_PER_DAY - 10), limiter)
