"""The web app colours the heatmap with its own copy of the rules. These cases keep both equal."""

import json
from pathlib import Path
from typing import Any

import pytest

from truck_routing.features.risk.domain import Weather, assess

CASES = json.loads(
    (Path(__file__).parents[5] / "fixtures" / "risk-cases.json").read_text(encoding="utf-8")
)["cases"]


@pytest.mark.parametrize("case", CASES, ids=str)
def test_matches_the_shared_cases(case: dict[str, Any]) -> None:
    readings = (case["wind"], case["rain"], case["snow"])
    weather = None if None in readings else Weather(*readings)
    result = assess(weather, case["load"])
    assert result.level == case["level"]
    assert list(result.causes) == case["causes"]
    assert result.load_rule_applied is case["load_rule_applied"]
