"""mvp-gate task 5 (R2.3): the scoreline fit's arithmetic by hand, for the survivors the run found in it: each
value's standard error and interval, the edges of what can be fitted, and a keeper's row (mvp-scoreline C6).
"""

from __future__ import annotations

import math
import statistics

import pytest

from fantadamus.engine.recalibrate import ScoreRow, adjusted, counts, scoreline_fit

Z = statistics.NormalDist().inv_cdf(0.95)


def _keeper(player: str, conceded: int, rating: float, *, scored: int = 0, goals: int = 0) -> ScoreRow:
    return ScoreRow(
        round=1, role="P", player=player, rating=rating, conceded=conceded, scored=scored, goals=goals
    )


def _defender(player: str, conceded: int, scored: int, rating: float) -> ScoreRow:
    return ScoreRow(round=1, role="D", player=player, rating=rating, conceded=conceded, scored=scored)


TWO_EACH = [
    _keeper("k1", 0, 7.0, scored=2),
    _keeper("k1", 2, 6.2, scored=0),
    _keeper("k2", 1, 6.5, scored=1),
    _keeper("k2", 3, 5.9, scored=4),
]
"""Within each keeper: one goal more conceded, 0.4 less (k1) and 0.3 less (k2), over two goals each: 0.35 a
goal, missing each start by 0.05, on 4 starts less 2 keepers less 1 value, one degree of freedom."""


def test_a_value_its_standard_error_and_its_interval() -> None:
    fit = scoreline_fit(TWO_EACH)
    (beta,) = fit.slopes
    assert (beta.name, beta.count, beta.players) == ("KEEPER_BETA", 4, 2)
    assert beta.value == pytest.approx(0.35)
    error = math.sqrt(4 * 0.05**2 / 1 / 4)  # residual sum of squares over its freedom, over 4 for x's spread
    assert error == pytest.approx(0.05)
    assert beta.low == pytest.approx(0.35 - Z * error)
    assert beta.high == pytest.approx(0.35 + Z * error)


def test_three_starts_each() -> None:
    rows = [
        _keeper("k1", 0, 7.0),
        _keeper("k1", 1, 6.5),
        _keeper("k1", 2, 6.3),
        _keeper("k2", 1, 6.4),
        _keeper("k2", 3, 5.8),
        _keeper("k2", 2, 6.0),
    ]
    (beta,) = scoreline_fit(rows).slopes
    assert beta.value == pytest.approx(1.3 / 4)  # minus the sum of x times y within each, over x's spread, 4
    error = math.sqrt(29 / 1200 / 3 / 4)  # residuals 0.075, -0.1, 0.025 and 1/120, 7/120, -8/120; 3 free
    assert beta.high - beta.value == pytest.approx(Z * error)


def test_what_cant_be_fitted_and_why() -> None:
    one_keeper = [_keeper("k1", 0, 7.0), _keeper("k1", 2, 6.2)]
    no_freedom = [_defender("d1", 0, 1, 6.5), _defender("d1", 2, 0, 5.9)]
    no_freedom += [_defender("d2", 1, 2, 6.3), _defender("d2", 1, 1, 5.7)]  # 4 starts, 2 players, 2 values
    fit = scoreline_fit([*no_freedom, *one_keeper])
    assert fit.slopes == []
    assert fit.missing == [
        "CONCEDED_VOTE_D, SCORED_VOTE_D: their side's goals don't move enough within their own matches "
        "to fit them",
        "CONCEDED_VOTE_C, SCORED_VOTE_C: fewer than two players with two starts each",
        "CONCEDED_VOTE_A, SCORED_VOTE_A: fewer than two players with two starts each",
        "KEEPER_BETA: fewer than two players with two starts each",
    ]


def test_a_role_that_cant_be_fitted_leaves_the_next_alone() -> None:
    fit = scoreline_fit([_defender("d1", 0, 1, 6.5), *TWO_EACH])
    assert [slope.name for slope in fit.slopes] == ["KEEPER_BETA"]
    assert fit.value("KEEPER_BETA", 0.0) == pytest.approx(0.35)
    assert fit.value("CONCEDED_VOTE_D", 0.31) == 0.31  # not fitted: the value it had


def test_one_start_says_nothing_within_a_player() -> None:
    fit = scoreline_fit([_keeper("k0", 4, 5.0), *TWO_EACH])  # first, and alone
    (beta,) = fit.slopes
    assert beta.value == pytest.approx(0.35)
    assert (beta.count, beta.players) == (4, 2)


def test_a_keepers_row() -> None:
    """A keeper's rating isn't lifted by goals, and is fitted on the goals his side concedes alone."""
    row = _keeper("k1", 2, 6.0, scored=3, goals=1)
    assert adjusted(row) == 6.0
    assert counts(row) == [2.0]
    assert counts(_defender("d1", 2, 3, 6.0)) == [2.0, 3.0]
