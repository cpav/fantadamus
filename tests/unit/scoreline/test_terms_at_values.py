"""mvp-gate task 5 (R2.3): the terms the hand-worked tests reach only with every value at 0, at known values
instead: the card's defence term for each side (mvp-scoreline C8), and a keeper's with no rating to measure
him by (C2), with his answer's cameo at nothing."""

from __future__ import annotations

import pytest

from fantadamus.domains.cards import Season, defence_scoreline, match_numbers
from fantadamus.domains.odds.gold import team_xg
from fantadamus.engine import constants, keepers
from fantadamus.engine.outfield import vote_weight
from fantadamus.engine.rank import Scoring
from tests.cards_data import ALFA, AT, BETA, odds_row
from tests.roles_data import keeper

CLASSIC = Scoring(goal=3, penalty_scored=3, assist=1, yellow=-0.5, clean_sheet=1, goal_conceded=-1)
SEASON = Season(
    played=10,
    goals_for_per_match=1.4,
    goals_against_per_match=1.2,
    wins=None,
    draws=None,
    losses=None,
    form=None,
)


@pytest.mark.parametrize(
    ("conceded", "scored", "term"),
    [(0.3, 0.1, 0.09 + 0.04), (0.3, 0.0, 0.09), (0.0, 0.1, 0.04), (0.0, 0.0, 0.0)],
)
def test_a_defence_term_by_hand(
    monkeypatch: pytest.MonkeyPatch, conceded: float, scored: float, term: float
) -> None:
    """Expected 1.8 for and 0.9 against, a season of 1.4 and 1.2: -c x (0.9 - 1.2) + s x (1.8 - 1.4)."""
    monkeypatch.setattr(constants, "CONCEDED_VOTE_D", conceded)
    monkeypatch.setattr(constants, "SCORED_VOTE_D", scored)
    assert defence_scoreline(SEASON, 1.8, 0.9) == pytest.approx(term)
    assert defence_scoreline(None, 1.8, 0.9) is None


def test_each_side_of_a_card_has_its_own(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(constants, "CONCEDED_VOTE_D", 0.3)
    monkeypatch.setattr(constants, "SCORED_VOTE_D", 0.1)
    xg = team_xg([odds_row(0.50, 0.27, 0.23, p_over=0.52)], [ALFA, BETA], home="alfa", away="beta", as_of=AT)
    assert xg is not None
    found = match_numbers(xg, "alfa", "beta", {"alfa": ALFA, "beta": BETA})
    for side, scored, against in ((found.home, xg.home_xg, xg.away_xg), (found.away, xg.away_xg, xg.home_xg)):
        assert side.season is not None
        by_hand = -0.3 * (against - side.season.goals_against_per_match) + 0.1 * (
            scored - side.season.goals_for_per_match
        )
        assert side.defence_scoreline == pytest.approx(by_hand)
    assert found.home.defence_scoreline != pytest.approx(found.away.defence_scoreline)


@pytest.mark.parametrize(("rated", "average"), [(0, None), (8, None), (0, 6.2)])
def test_a_keeper_with_nothing_to_measure_him_by(rated: int, average: float | None) -> None:
    """No rated games or no average: the opponent's expected goals from the league's, 1.1 against 1.3."""
    unmeasured = keeper(rated_appearances=rated, average_rating=average)
    assert keepers.scoreline(unmeasured) == pytest.approx(-constants.KEEPER_BETA * (1.1 - 1.3))


def test_a_keeper_never_comes_on() -> None:
    found = keepers.value(keeper(), CLASSIC)
    assert (found.p_cameo, found.e_cameo) == (0.0, 0.0)


def test_no_average_no_weight() -> None:
    """A player's own matches count only with his average rating to measure them from."""
    assert vote_weight(5, None) == 0.0
    assert vote_weight(0, 6.2) == 0.0
    assert vote_weight(5, 6.2) == pytest.approx(5 / (5 + constants.VOTE_WEIGHT))
