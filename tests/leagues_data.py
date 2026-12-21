"""Synthetic rules and squads for `mvp-leagues`' tests. Clubs and players are invented."""

from __future__ import annotations

import datetime as dt
from typing import Any

from fantadamus.contracts.league import LeagueRules, LineupRules
from fantadamus.league.rules import CLASSIC
from fantadamus.league.squads import SquadPlayer

AT = dt.datetime(2026, 12, 21, 9, tzinfo=dt.UTC)
LATER = AT + dt.timedelta(hours=1)
LINEUP = LineupRules(
    format="head_to_head",
    thresholds=[66, 72],
    bench_size=7,
    substitutions=5,
    substitution_mode="same_role",
    formations=["3-4-3", "4-4-2"],
)
RULES = CLASSIC.model_copy(update={"lineup": LINEUP})
LINEUP_INPUT: dict[str, Any] = LINEUP.model_dump(exclude_none=True)


def rules_with(**points: float) -> LeagueRules:
    """`RULES` with some events' points changed."""
    rows = [
        row.model_copy(update={"points": points[row.event]}) if row.event in points else row
        for row in RULES.events
    ]
    return RULES.model_copy(update={"events": rows})


def squad(*ids: int) -> list[SquadPlayer]:
    return [SquadPlayer(player_id=i, name=f"Player {i}", club="Alfa", role="C") for i in ids]
