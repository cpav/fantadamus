"""mvp-app AT-7 (R6; design C5, C6): calibration works out a player's chances as an answer does, and a
player's events are priced in one place."""

from __future__ import annotations

import ast
import re
from pathlib import Path
from typing import get_args

import pytest

from fantadamus.contracts.types import Role
from fantadamus.contracts.xy.league import EventName
from fantadamus.domains.review import Events, Round, real_counts
from fantadamus.engine.points import event_points, real_points
from fantadamus.league.rules import CLASSIC, scoring_for

SRC = Path(__file__).resolve().parents[3] / "src" / "fantadamus"
OWN = {"availability", "penalty_order", "penalty_share"}
ROLES: list[Role] = ["P", "D", "C", "A"]


def test_at7_calibration_calls_none_of_them() -> None:
    tree = ast.parse((SRC / "advice" / "calibrate.py").read_text(encoding="utf-8"))
    calls = [node.func for node in ast.walk(tree) if isinstance(node, ast.Call)]
    called = {func.id for func in calls if isinstance(func, ast.Name)}
    imported = {
        alias.name for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) for alias in node.names
    }
    assert OWN.isdisjoint(called | imported)


def test_at7_every_event_is_counted_in_one_place() -> None:
    events = Events(1, 1, 0, 1, 1, 0, 0, 2, 0)
    assert set(real_counts(Round(6.5, events), "P", 2)) == set(get_args(EventName))


def test_at7_the_review_keeps_no_bonuses_of_its_own() -> None:
    text = (SRC / "domains" / "review.py").read_text(encoding="utf-8")
    assert not re.findall(
        r"^(GOAL|ASSIST|YELLOW|RED|PENALTY_MISSED|PENALTY_SAVED|CONCEDED|OWN_GOAL) = ", text, re.M
    )


@pytest.mark.parametrize("role", ROLES)
def test_at7_the_model_and_the_review_price_the_same_counts_alike(role: Role) -> None:
    counts = {"goal": 2.0, "penalty_scored": 1.0, "assist": 1.0, "yellow_card": 1.0, "clean_sheet": 1.0}
    counts["goal_conceded"] = 3.0
    values: dict[str, float] = {row.event: row.points for row in CLASSIC.events if role in row.roles}
    model = event_points(
        scoring_for(CLASSIC, role),
        goals=2.0,
        penalties=1.0,
        assists=1.0,
        yellows=1.0,
        clean_sheets=1.0,
        conceded=3.0,
    )
    points, missing = real_points(values, counts)
    assert points == pytest.approx(model)
    assert missing == set()
