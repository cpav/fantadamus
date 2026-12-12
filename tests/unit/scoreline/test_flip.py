"""mvp-gate task 5 (R2.3): what would flip a comparison by the opponent's expected goals, at known values: the
leader's opponent's expected goals at which his key falls to the trailer's (mvp-scoreline C5); none when his
role's value per goal conceded is 0, or his opponent isn't known."""

from __future__ import annotations

import pytest

from fantadamus.engine import constants
from fantadamus.engine.outfield import OutfieldInputs, compare, value
from fantadamus.engine.rank import Scoring, key
from tests.roles_data import outfield

CLASSIC = Scoring(goal=3, penalty_scored=3, assist=1, yellow=-0.5, clean_sheet=1, goal_conceded=-1)


def _player(name: str, average: float, **changes: object) -> OutfieldInputs:
    known = {"opponent_xg": 1.0, "club_conceded_per_match": 1.2} | changes
    return outfield(
        "D", None, name=name, rated_appearances=10, appearances=10, average_rating=average, **known
    )


@pytest.fixture
def values(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(constants, "CONCEDED_VOTE_D", 0.3)
    monkeypatch.setattr(constants, "SCORED_VOTE_D", 0.1)


@pytest.mark.usefixtures("values")
def test_the_opponents_goals_that_flip_it() -> None:
    ahead, behind = _player("Ahead", 6.4), _player("Behind", 6.2)
    found = compare(ahead, behind, CLASSIC)
    assert found.verdict.first == "Ahead"
    at = found.flip_opponent_xg
    assert at is not None
    assert 1.0 < at < constants.XG_RANGE[1]
    trailer = value(behind, CLASSIC).key

    def leader(opponent_xg: float) -> float:
        return key(**value(ahead.model_copy(update={"opponent_xg": opponent_xg}), CLASSIC).figures())

    assert leader(at) == pytest.approx(trailer, abs=1e-3)
    assert leader(at + 0.01) < trailer < leader(at - 0.01)


@pytest.mark.usefixtures("values")
def test_no_flip_without_the_opponent() -> None:
    ahead, behind = _player("Ahead", 6.4, opponent_xg=None), _player("Behind", 6.2)
    assert compare(ahead, behind, CLASSIC).flip_opponent_xg is None


def test_no_flip_with_the_value_at_0(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(constants, "CONCEDED_VOTE_D", 0.0)
    assert compare(_player("Ahead", 6.4), _player("Behind", 6.2), CLASSIC).flip_opponent_xg is None
