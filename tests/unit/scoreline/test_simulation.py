"""mvp-scoreline task 2.2 (R2.2): a starter's own noise is trimmed by the score's share of his spread, and
clamped at 0 once that share alone passes it; with no values, it's today's."""

from __future__ import annotations

import pytest

from fantadamus.engine import constants, outfield
from fantadamus.engine.constants import VOTE_NOISE
from fantadamus.engine.simulate import outfield_player
from fantadamus.league.rules import CLASSIC, scoring_for
from tests.roles_data import outfield as player

SCORING = scoring_for(CLASSIC, "D")


def built(against: float) -> float:
    inputs = player("D", None, team_xg=1.0, opponent_xg=against)
    return outfield_player(1, inputs, outfield.value(inputs, SCORING), SCORING, (0, 0)).vote_noise


def test_the_noise_is_clamped_at_0(monkeypatch: pytest.MonkeyPatch) -> None:
    """At 0.35 a goal conceded the score's share passes 0.6² once the opponent is expected to score
    0.36 / 0.35², about 2.94: below it his own noise is what's left, from there on nothing."""
    monkeypatch.setattr(constants, "CONCEDED_VOTE_D", 0.0)
    monkeypatch.setattr(constants, "SCORED_VOTE_D", 0.0)
    assert built(3.5) == VOTE_NOISE  # no values: today's noise
    monkeypatch.setattr(constants, "CONCEDED_VOTE_D", 0.35)
    assert built(2.0) == pytest.approx((VOTE_NOISE**2 - 0.35**2 * 2.0) ** 0.5)
    assert built(0.36 / 0.35**2 + 0.01) == 0.0
    assert built(3.5) == 0.0
