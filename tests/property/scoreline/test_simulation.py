"""mvp-scoreline P3 (R2.1, R2.2): however a starter is built, his simulated vote keeps his expected vote as
its mean, and his own noise and the score's share add up to today's spread, unless the score's share alone
passes it."""

from __future__ import annotations

import math

import pytest
from hypothesis import given
from hypothesis import strategies as st

from fantadamus.contracts.types import Role
from fantadamus.engine import constants, outfield
from fantadamus.engine.constants import GOAL_VOTE_LIFT, VOTE_NOISE
from fantadamus.engine.simulate import outfield_player
from fantadamus.league.rules import CLASSIC, scoring_for
from tests.roles_data import outfield as player

OUTFIELD: list[Role] = ["D", "C", "A"]
xg = st.floats(min_value=0.2, max_value=4.0)
value = st.floats(min_value=0.0, max_value=0.6)


@given(st.sampled_from(OUTFIELD), value, value, xg, xg, st.integers(0, 30))
def test_p3_mean_and_spread_kept(
    role: Role, c: float, s: float, for_: float, against: float, rated: int
) -> None:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(constants, f"CONCEDED_VOTE_{role}", c)
        patch.setattr(constants, f"SCORED_VOTE_{role}", s)
        inputs = player(
            role,
            None,
            rated_appearances=rated,
            appearances=rated,
            average_rating=6.2 if rated else None,
            team_xg=for_,
            opponent_xg=against,
            club_conceded_per_match=1.2,
        )
        scoring = scoring_for(CLASSIC, role)
        worth = outfield.value(inputs, scoring)
        built = outfield_player(1, inputs, worth, scoring, (0, 0))
    mean = built.lowered_vote + GOAL_VOTE_LIFT * worth.e_goals - c * against + s * for_
    assert mean == pytest.approx(worth.expected_vote)
    share = c * c * against + s * s * for_
    if share <= VOTE_NOISE**2:
        assert built.vote_noise**2 + share == pytest.approx(VOTE_NOISE**2)
    else:
        assert built.vote_noise == 0.0
    assert (built.conceded_vote, built.scored_vote) == (c, s)
    assert not math.isnan(built.vote_noise)
