"""Shared by the `mvp-scoreline` fit tests: invented starts, each rating made from its player's own level and
known values per goal, with or without a little noise that repeats from run to run."""

from __future__ import annotations

import datetime as dt
import hashlib
import math

from fantadamus.contracts.types import Role
from fantadamus.domains.ratings.silver import MatchRatingRow
from fantadamus.engine.constants import GOAL_VOTE_LIFT
from fantadamus.engine.recalibrate import ScoreRow

VALUES: dict[str, tuple[float, float]] = {
    "P": (0.15, 0.0),
    "D": (0.35, 0.10),
    "C": (0.12, 0.24),
    "A": (0.05, 0.15),
}
"""Each role's values per goal conceded and scored, as the invented ratings are made."""


def noise(role: str, player: int, round_: int) -> float:
    """A repeatable wobble of about a third of a point for each start, unrelated to its score: a normal draw
    made from two uniforms out of the start's hash (Box-Muller)."""
    digest = hashlib.sha256(f"{role}-{player}-{round_}".encode()).digest()
    first = (int.from_bytes(digest[:8], "big") + 1) / 2**64
    second = int.from_bytes(digest[8:16], "big") / 2**64
    return 0.35 * math.sqrt(-2.0 * math.log(first)) * math.cos(2.0 * math.pi * second)


def starts(
    rounds: range = range(1, 9),
    players: int = 12,
    *,
    noisy: bool = True,
    values: dict[str, tuple[float, float]] = VALUES,
) -> list[ScoreRow]:
    """`players` players of each role, each starting every round, at a level of his own; each round's score
    for his side moves with the round and the player, and a forward scores now and then."""
    found = []
    for role in ("P", "D", "C", "A"):
        conceded_value, scored_value = values[role]
        for player in range(players):
            level = 5.6 + (player % 5) * 0.2
            for round_ in rounds:
                conceded = (round_ * 3 + player) % 4
                scored = (round_ + player * 2) % 3
                goals = 1 if role == "A" and (round_ + player) % 4 == 0 and scored else 0
                rating = level - conceded_value * conceded + scored_value * scored
                rating += (GOAL_VOTE_LIFT * goals if role != "P" else 0.0) + (
                    noise(role, player, round_) if noisy else 0.0
                )
                found.append(
                    ScoreRow(
                        round=round_,
                        role=role,
                        player=f"club{player % 3}|{role}{player}",
                        rating=rating,
                        conceded=conceded,
                        scored=scored,
                        goals=goals,
                    )
                )
    return found


def page_rows(
    round_: int, *, home_goals: int | None, away_goals: int | None, at: dt.datetime
) -> list[MatchRatingRow]:
    """A round's silver rows as the ratings page gives them: two starters a side, rated by two desks, and a
    substitute."""
    rows = []
    players: list[tuple[str, str, Role, bool, int]] = [
        ("alfa", "UNO A.", "D", False, 0),
        ("alfa", "DUE A.", "A", False, 1),
        ("beta", "TRE B.", "D", False, 0),
        ("beta", "SEI B.", "C", True, 0),
    ]
    for club, name, role, came_on, goals in players:
        for desk, rating in (("Fantacalcio.it", 6.0), ("Roma", 6.5)):
            rows.append(
                MatchRatingRow(
                    source_url=f"https://example.org/voti/{round_}-giornata",
                    captured_at=at,
                    content_sha256=f"r{round_}",
                    round=round_,
                    home="alfa",
                    away="beta",
                    club=club,
                    name=name,
                    role=role,
                    came_on=came_on,
                    minutes=None,
                    desk=desk,
                    rating=rating,
                    goals=goals,
                    home_goals=home_goals,
                    away_goals=away_goals,
                )
            )
    return rows
