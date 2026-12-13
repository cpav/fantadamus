"""What a player's events are worth: the one place a league's points meet his counts (mvp-rules C2, C3).

The player models pass expected counts and the simulation passes drawn ones, for outfield players and keepers
alike. Events too rare to change the spread are a fixed term in both, so that a player's simulated mean stays
his model's.
"""

from __future__ import annotations

import math
from collections.abc import Mapping

from fantadamus.contracts.types import Role
from fantadamus.engine.constants import (
    OWN_GOAL_RATE,
    PENALTY_CONVERSION,
    PENALTY_RATE,
    PENALTY_SAVED_SHARE,
    RED_RATE,
)
from fantadamus.engine.rank import Scoring

PENALTIES_SAVED = PENALTY_RATE * (1 - PENALTY_CONVERSION) * PENALTY_SAVED_SHARE
"""A keeper's expected saves in a start: the chance his opponents get a penalty, miss it, and he saved it."""


def event_points(
    scoring: Scoring,
    *,
    goals: float = 0.0,
    penalties: float = 0.0,
    assists: float = 0.0,
    yellows: float = 0.0,
    clean_sheets: float = 0.0,
    conceded: float = 0.0,
) -> float:
    return (
        scoring.goal * goals
        + scoring.penalty_scored * penalties
        + scoring.assist * assists
        + scoring.yellow * yellows
        + scoring.clean_sheet * clean_sheets
        + scoring.goal_conceded * conceded
    )


def real_points(values: Mapping[str, float], counts: Mapping[str, float | None]) -> tuple[float, set[str]]:
    """What a player's real events are worth (mvp-app R6.2): each event's value times its count, and the
    events with a value whose count the reads don't have, which are named, never guessed. An event with no
    count at all is worth nothing here; the review gives a count, or None, for every event (`real_counts`)."""
    counted = [value * count for event, value in values.items() if (count := counts.get(event)) is not None]
    missing = {
        event for event, value in values.items() if value and event in counts and counts[event] is None
    }
    return math.fsum(counted), missing


def rare_points(
    scoring: Scoring, role: Role, *, penalties_missed: float = 0.0, penalties_saved: float = 0.0
) -> float:
    """What the rare events are worth in a start, on average (R1.3)."""
    return (
        scoring.penalty_missed * penalties_missed
        + scoring.penalty_saved * penalties_saved
        + scoring.red * RED_RATE[role]
        + scoring.own_goal * OWN_GOAL_RATE[role]
    )
