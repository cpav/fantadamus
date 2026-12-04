"""mvp-scoreline AT-2 (R1.3, R1.4): each role's values reach its players' expected vote, and a keeper's goals
conceded are priced by `KEEPER_BETA`, his numbers unchanged."""

from __future__ import annotations

import pytest

from fantadamus.contracts.types import Role
from fantadamus.engine import constants, keepers, outfield
from fantadamus.league.rules import CLASSIC, scoring_for
from tests.roles_data import keeper
from tests.roles_data import outfield as player

pytestmark = pytest.mark.usefixtures("start_values")  # numbers worked out by hand on the starting values

OUTFIELD: tuple[Role, ...] = ("D", "C", "A")
HARD = {"team_xg": 1.1, "opponent_xg": 1.7}
EASY = {"team_xg": 1.9, "opponent_xg": 0.9}
USUAL = {"club_goals_per_match": 1.5, "club_conceded_per_match": 1.0, "league_goals_per_match": 1.3}


@pytest.mark.parametrize("role", OUTFIELD)
def test_at2_each_role_and_keepers(monkeypatch: pytest.MonkeyPatch, role: Role) -> None:
    """With only his role's values set, the gap between a hard and an easy fixture is his role's: c x 0.8 for
    the goals against and s x 0.8 for the goals for, at any record (the club's usual cancels)."""
    monkeypatch.setattr(constants, "FIXTURE_EFFECT", 0.0)
    monkeypatch.setattr(constants, f"CONCEDED_VOTE_{role}", 0.3)
    monkeypatch.setattr(constants, f"SCORED_VOTE_{role}", 0.1)
    scoring = scoring_for(CLASSIC, role)
    for record in ({}, {"rated_appearances": 12, "appearances": 12, "average_rating": 6.3}):
        hard = outfield.value(player(role, None, **USUAL, **record, **HARD), scoring)
        easy = outfield.value(player(role, None, **USUAL, **record, **EASY), scoring)
        assert easy.expected_vote - hard.expected_vote == pytest.approx(0.3 * 0.8 + 0.1 * 0.8)
        assert easy.scoreline - hard.scoreline == pytest.approx(0.3 * 0.8 + 0.1 * 0.8)
    for other in (each for each in OUTFIELD if each != role):
        hard = outfield.value(player(other, None, **USUAL, **HARD), scoring_for(CLASSIC, other))
        assert hard.scoreline == 0.0, f"{other} takes {role}'s values"


def test_at2_a_keepers_term_is_shown_and_his_numbers_kept() -> None:
    """A keeper with 8 rated games and 9 goals conceded, at an opponent expected to score 1.1, in a league
    of 1.3: his term is -0.35 x ((1.1 - 1.3) - 8/17 x (9/8 - 1.3)), and his expected vote is what it was."""
    value = keepers.value(keeper(), scoring_for(CLASSIC, "P"))
    assert value.scoreline == pytest.approx(-0.35 * ((1.1 - 1.3) - 8 / 17 * (9 / 8 - 1.3)))
    assert value.expected_vote == pytest.approx(value.skill - 0.35 * 1.1)
    assert value.expected_vote == pytest.approx(6.0 + 8 / 17 * 0.2 + value.scoreline)
