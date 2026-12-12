"""mvp-scoreline AT-3 (R2.1 to R2.3): each starter's simulated vote follows his match's drawn score, so one
club's defenders rise and fall together and the two sides move apart, each spread kept; with the values at 0,
today's draws exactly."""

from __future__ import annotations

import hashlib
import statistics
from collections.abc import Iterator

import pytest

from fantadamus.contracts.types import Role
from fantadamus.engine import constants, keepers, outfield
from fantadamus.engine.simulate import SimPlayer, draw_marked, keeper_player, outfield_player
from fantadamus.league.rules import CLASSIC, scoring_for
from tests.roles_data import keeper
from tests.roles_data import outfield as player

# Every test starts from the starting values and sets the one it studies: the first test's `start_values` used
# to carry over to the rest, so that one of them failed when run on its own (found by mvp-gate task 5).
pytestmark = pytest.mark.usefixtures("start_values")

MATCH = (1.6, 1.2)
"""Alfa at home, expected to score 1.6; Beta away, 1.2."""
HOME, AWAY = (0, 0), (0, 1)
USUAL = {"club_goals_per_match": 1.4, "club_conceded_per_match": 1.3, "league_goals_per_match": 1.3}


def a_starter(player_id: int, role: Role, side: tuple[int, int]) -> SimPlayer:
    """A regular starter of `role`: 20 rated games at 6.1, on `side`, sure to start."""
    for_, against = MATCH if side == HOME else MATCH[::-1]
    inputs = player(
        role,
        None,
        rated_appearances=20,
        appearances=20,
        average_rating=6.1,
        team_xg=for_,
        opponent_xg=against,
        p_start=1.0,
        p_cameo=0.0,
        **USUAL,
    )
    scoring = scoring_for(CLASSIC, role)
    return outfield_player(player_id, inputs, outfield.value(inputs, scoring), scoring, side)


def lineup() -> list[SimPlayer]:
    """Alfa's two defenders and a midfielder, Beta's forward and defender, and a keeper each side."""
    keepers_ = []
    for player_id, club, side in ((10, "alfa", HOME), (20, "beta", AWAY)):
        against = MATCH[1] if side == HOME else MATCH[0]
        inputs = keeper(club=club, opponent_xg=against, p_start=1.0)
        value = keepers.value(inputs, scoring_for(CLASSIC, "P"))
        keepers_.append(keeper_player(player_id, inputs, value, scoring_for(CLASSIC, "P"), side))
    return [
        a_starter(1, "D", HOME),
        a_starter(2, "D", HOME),
        a_starter(3, "C", HOME),
        a_starter(4, "A", AWAY),
        a_starter(5, "D", AWAY),
        *keepers_,
    ]


def votes(rounds: int, seed: int = 7) -> Iterator[dict[int, float]]:
    """Each round's pure votes, the formula rules' marks, by player ID."""
    for _, _, marks in draw_marked(lineup(), [MATCH], rounds=rounds, seed=seed, marking=True):
        yield {player_id: mark.vote for player_id, mark in marks.items()}


def digest(rounds: int = 400, seed: int = 7) -> str:
    """Every score and mark of `rounds` seeded rounds, hashed. Each number is rounded to six decimals first:
    the maths library's last bit differs between macOS and Linux, and the digest must hold on both."""
    seen = []
    for scores, goals, marks in draw_marked(lineup(), [MATCH], rounds=rounds, seed=seed, marking=True):
        seen.append(
            repr(sorted((key, round(value, 6)) for key, value in scores.items() if value is not None))
        )
        seen.append(repr(goals))
        seen.append(
            repr(
                sorted(
                    (key, mark.role, round(mark.vote, 6), mark.bonus_or_goal) for key, mark in marks.items()
                )
            )
        )
    return hashlib.sha256("\n".join(seen).encode()).hexdigest()[:16]


TODAY = "8f7082f578b2f700"
"""The digest of today's draws, recorded with the code before this task (task 2.1)."""


def test_at3_today_with_the_values_at_0(start_values: None) -> None:
    assert digest() == TODAY


def correlation(rounds: list[dict[int, float]], a: int, b: int) -> float:
    pairs = [(each[a], each[b]) for each in rounds if a in each and b in each]
    return statistics.correlation([x for x, _ in pairs], [y for _, y in pairs])


def test_at3_one_defence_moves_together(monkeypatch: pytest.MonkeyPatch) -> None:
    """Alfa's two defenders are drawn apart today; at 0.35 a goal conceded, they rise and fall together."""
    apart = list(votes(4000))
    monkeypatch.setattr(constants, "CONCEDED_VOTE_D", 0.35)
    together = list(votes(4000))
    assert abs(correlation(apart, 1, 2)) < 0.06
    assert correlation(together, 1, 2) > 0.2


def test_at3_two_sides_move_apart(monkeypatch: pytest.MonkeyPatch) -> None:
    """With defenders losing 0.35 a goal conceded and forwards gaining 0.30 a goal their team scores, Alfa's
    defender and Beta's forward move against each other: Beta's goals lift one and sink the other."""
    monkeypatch.setattr(constants, "CONCEDED_VOTE_D", 0.35)
    monkeypatch.setattr(constants, "SCORED_VOTE_A", 0.30)
    drawn = list(votes(4000))
    assert correlation(drawn, 1, 4) < -0.15


def test_at3_each_spread_kept(monkeypatch: pytest.MonkeyPatch) -> None:
    """A defender's vote spreads as much with the values set as without: the score's share comes out of his
    own noise."""
    before = statistics.pstdev([each[1] for each in votes(6000)])
    monkeypatch.setattr(constants, "CONCEDED_VOTE_D", 0.35)
    monkeypatch.setattr(constants, "SCORED_VOTE_D", 0.10)
    after = statistics.pstdev([each[1] for each in votes(6000)])
    assert after == pytest.approx(before, rel=0.05)
