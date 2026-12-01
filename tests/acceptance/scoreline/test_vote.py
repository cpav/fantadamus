"""mvp-scoreline AT-1 (R1.1, R1.2, R1.5): a defender's expected vote, by hand, at two fixtures; and today's,
with the values at 0."""

from __future__ import annotations

import pytest

from fantadamus.engine import constants, outfield
from fantadamus.league.rules import CLASSIC, scoring_for
from tests.roles_data import outfield as player

DEFENDER = {
    "rated_appearances": 20,
    "appearances": 20,
    "average_rating": 6.2,
    "club_goals_per_match": 1.5,
    "club_conceded_per_match": 1.0,
    "league_goals_per_match": 1.3,
}


def test_at1_a_defender_at_two_fixtures(monkeypatch: pytest.MonkeyPatch) -> None:
    """His club usually scores 1.5 and concedes 1.0; at 0.35 a goal conceded and 0.10 a goal scored, with 20
    rated games (w = 2/3), a hard match (1.1 for, 1.7 against) takes 0.243 from him and an easy one (1.9,
    0.9) adds 0.117. Nothing else in his value moves."""
    monkeypatch.setattr(constants, "FIXTURE_EFFECT", 0.0)
    monkeypatch.setattr(constants, "CONCEDED_VOTE_D", 0.35)
    monkeypatch.setattr(constants, "SCORED_VOTE_D", 0.10)
    scoring = scoring_for(CLASSIC, "D")
    w = 20 / 30
    hard = outfield.value(player("D", None, **DEFENDER, team_xg=1.1, opponent_xg=1.7), scoring)
    easy = outfield.value(player("D", None, **DEFENDER, team_xg=1.9, opponent_xg=0.9), scoring)
    hard_term = -0.35 * ((1.7 - 1.3) - w * (1.0 - 1.3)) + 0.10 * ((1.1 - 1.3) - w * (1.5 - 1.3))
    easy_term = -0.35 * ((0.9 - 1.3) - w * (1.0 - 1.3)) + 0.10 * ((1.9 - 1.3) - w * (1.5 - 1.3))
    assert hard.scoreline == pytest.approx(hard_term)
    assert hard_term == pytest.approx(-0.243333, abs=1e-6)
    assert easy.scoreline == pytest.approx(easy_term)
    assert easy_term == pytest.approx(0.116667, abs=1e-6)
    assert hard.expected_vote == pytest.approx(6.0 + w * 0.2 + hard_term)
    assert easy.expected_vote == pytest.approx(6.0 + w * 0.2 + easy_term)
    monkeypatch.setattr(constants, "CONCEDED_VOTE_D", 0.0)
    monkeypatch.setattr(constants, "SCORED_VOTE_D", 0.0)
    plain = outfield.value(player("D", None, **DEFENDER, team_xg=1.1, opponent_xg=1.7), scoring)
    assert hard.e_start - plain.e_start == pytest.approx(hard_term)
    assert hard.e_goals == plain.e_goals
    assert hard.p_scores == plain.p_scores
    assert hard.e_cameo == plain.e_cameo


def test_at1_today_with_the_values_at_0(start_values: None) -> None:
    """With the values at 0 his vote is today's: 6.0 + 2/3 x 0.2 + 0.3 x (0.45 - 0.30), and no term."""
    defender = player("D", None, **DEFENDER, team_xg=1.1, opponent_xg=1.7)
    value = outfield.value(defender, scoring_for(CLASSIC, "D"))
    assert value.expected_vote == pytest.approx(6.0 + 20 / 30 * 0.2 + 0.3 * 0.15)
    assert value.scoreline == 0.0
