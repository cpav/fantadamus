"""mvp-scoreline task 1.1 (R1.3, R1.5): each role's values, read when they're asked for, and where they
start."""

from __future__ import annotations

import pytest

from fantadamus.contracts.types import Role
from fantadamus.engine import constants
from fantadamus.engine.outfield import expected_vote, fixture_effect, scoreline_values

VALUES = {"D": (0.31, 0.10), "C": (0.12, 0.24), "A": (0.07, 0.16)}


@pytest.mark.parametrize("role", ["D", "C", "A"])
def test_each_role_gets_its_values(monkeypatch: pytest.MonkeyPatch, role: Role) -> None:
    for each, (conceded, scored) in VALUES.items():
        monkeypatch.setattr(constants, f"CONCEDED_VOTE_{each}", conceded)
        monkeypatch.setattr(constants, f"SCORED_VOTE_{each}", scored)
    assert scoreline_values(role) == VALUES[role]


def test_a_keeper_gets_keeper_beta(monkeypatch: pytest.MonkeyPatch) -> None:
    """A keeper's vote already takes `KEEPER_BETA` for each goal conceded (method §A6), and nothing for his
    team's goals."""
    assert scoreline_values("P") == (constants.KEEPER_BETA, 0.0)
    monkeypatch.setattr(constants, "KEEPER_BETA", 0.2)
    assert scoreline_values("P") == (0.2, 0.0)


def test_the_values_start_at_0(start_values: None) -> None:
    """Their starting values, which the tests worked out by hand go back to: no value per goal, and the
    fixture term as the method had it."""
    assert [scoreline_values(role) for role in ("D", "C", "A")] == [(0.0, 0.0)] * 3
    assert constants.FIXTURE_EFFECT == 0.3
    assert constants.KEEPER_BETA == 0.35


def test_a_role_with_values_drops_the_fixture_term(
    monkeypatch: pytest.MonkeyPatch, start_values: None
) -> None:
    """mvp-scoreline task 6.3 (R1.2, R1.5; the owner's amendment of 2026-12-01): a role whose values are set
    takes the score's part of its vote instead of the fixture term; a role whose values are 0 keeps
    `FIXTURE_EFFECT`."""
    assert [fixture_effect(role) for role in ("D", "C", "A")] == [0.3] * 3
    monkeypatch.setattr(constants, "CONCEDED_VOTE_D", 0.31)
    assert [fixture_effect(role) for role in ("D", "C", "A")] == [0.0, 0.3, 0.3]
    monkeypatch.setattr(constants, "CONCEDED_VOTE_D", 0.0)
    monkeypatch.setattr(constants, "SCORED_VOTE_D", 0.11)
    assert fixture_effect("D") == 0.0, "either value set is enough"
    monkeypatch.setattr(constants, "FIXTURE_EFFECT", 0.2)
    assert fixture_effect("C") == 0.2, "read when it's called"
    vote = expected_vote(10, 6.5, p_win=0.6, p_loss=0.2, fixture=fixture_effect("D"))
    assert vote == pytest.approx(6.0 + 10 / 20 * 0.5)
    assert expected_vote(10, 6.5, p_win=0.6, p_loss=0.2) == pytest.approx(6.25 + 0.2 * 0.4)


def test_a_defenders_value_follows_the_score_not_the_odds(monkeypatch: pytest.MonkeyPatch) -> None:
    """mvp-scoreline task 6.3, through the whole model: with the defenders' values set, a defender's expected
    vote is the same at any P(win) and P(loss), and a midfielder's still moves 0.3 x (P(win) - P(loss))."""
    from fantadamus.engine import outfield
    from fantadamus.league.rules import CLASSIC, scoring_for
    from tests.roles_data import outfield as player

    monkeypatch.setattr(constants, "CONCEDED_VOTE_D", 0.31)
    monkeypatch.setattr(constants, "SCORED_VOTE_D", 0.112)
    for name in ("CONCEDED_VOTE_C", "SCORED_VOTE_C"):
        monkeypatch.setattr(constants, name, 0.0)

    def vote(role: Role, p_win: float, p_loss: float) -> float:
        inputs = player(role, None, p_win=p_win, p_loss=p_loss, team_xg=1.4, opponent_xg=1.2)
        return outfield.value(inputs, scoring_for(CLASSIC, role)).expected_vote

    assert vote("D", 0.7, 0.1) == pytest.approx(vote("D", 0.1, 0.7))
    assert vote("C", 0.7, 0.1) - vote("C", 0.1, 0.7) == pytest.approx(0.3 * 1.2)
