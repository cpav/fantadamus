"""mvp-scoreline P1 and P2 (R1.1, R1.5): with the values at 0 the vote is today's; with any values, a long
record measures the match from his club's usual, and none from the league's."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from fantadamus.contracts.types import Role
from fantadamus.engine import constants, outfield
from fantadamus.league.rules import CLASSIC, scoring_for
from tests.roles_data import outfield as player

pytestmark = pytest.mark.usefixtures("start_values")  # numbers worked out by hand on the starting values

OUTFIELD: list[Role] = ["D", "C", "A"]
roles = st.sampled_from(OUTFIELD)
xg = st.floats(min_value=0.2, max_value=4.0)
usual = st.floats(min_value=0.3, max_value=3.5)
average = st.floats(min_value=4.5, max_value=7.5)
chance = st.floats(min_value=0.0, max_value=1.0)
value_per_goal = st.floats(min_value=0.0, max_value=0.8)


@given(roles, st.integers(0, 38), average, chance, chance, xg, xg, usual, usual, usual)
def test_p1_the_values_at_0_change_nothing(
    role: Role,
    rated: int,
    mv: float,
    win: float,
    loss: float,
    team_xg: float,
    opponent_xg: float,
    usual_for: float,
    usual_against: float,
    league: float,
) -> None:
    assert scoreline_is_off()
    inputs = player(
        role,
        None,
        rated_appearances=rated,
        appearances=rated,
        average_rating=mv if rated else None,
        p_win=win,
        p_loss=loss,
        team_xg=team_xg,
        opponent_xg=opponent_xg,
        club_goals_per_match=usual_for,
        club_conceded_per_match=usual_against,
        league_goals_per_match=league,
    )
    value = outfield.value(inputs, scoring_for(CLASSIC, role))
    form = rated / (rated + 10) * (mv - 6.0) if rated else 0.0
    assert value.expected_vote == pytest.approx(6.0 + form + 0.3 * (win - loss))
    assert value.scoreline == 0.0


def scoreline_is_off() -> bool:
    """The module's own values, unpatched: all six at 0."""
    return all(
        getattr(constants, f"{kind}_VOTE_{role}") == 0.0
        for kind in ("CONCEDED", "SCORED")
        for role in OUTFIELD
    )


@given(roles, value_per_goal, value_per_goal, average, xg, xg, usual, usual, usual)
def test_p2_from_his_club_and_from_the_league(
    role: Role,
    c: float,
    s: float,
    mv: float,
    team_xg: float,
    opponent_xg: float,
    usual_for: float,
    usual_against: float,
    league: float,
) -> None:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(constants, "FIXTURE_EFFECT", 0.0)
        patch.setattr(constants, f"CONCEDED_VOTE_{role}", c)
        patch.setattr(constants, f"SCORED_VOTE_{role}", s)
        common = {
            "team_xg": team_xg,
            "opponent_xg": opponent_xg,
            "club_goals_per_match": usual_for,
            "club_conceded_per_match": usual_against,
            "league_goals_per_match": league,
        }
        scoring = scoring_for(CLASSIC, role)
        none = outfield.value(player(role, None, **common), scoring)
        expected = 6.0 - c * (opponent_xg - league) + s * (team_xg - league)
        assert none.expected_vote == pytest.approx(expected, abs=1e-9)
        n = 10**7
        record = {"rated_appearances": n, "appearances": n, "average_rating": mv}
        long = outfield.value(player(role, None, **record, **common), scoring)
        expected = mv - c * (opponent_xg - usual_against) + s * (team_xg - usual_for)
        assert long.expected_vote == pytest.approx(expected, abs=1e-4)
