"""mvp-gate task 5 (R2.3): the parts of the scoreline check and proposal that the run found unchecked: the
rows kept from the page, a held-out error by hand, the decision's edges, a vote at kickoff by hand, the check
before kickoff and the proposal as it prints (mvp-scoreline C6 to C8)."""

from __future__ import annotations

import datetime as dt
import math

import pytest

from fantadamus.domains.recalibration import (
    ErrorCheck,
    KickoffVote,
    RatingFold,
    _before_kickoff,
    _decided_error,
    _deviation_error,
    _values,
    _vote,
    check_scoreline,
    propose,
    render_proposal,
    scoreline_proposed,
    scoreline_rows,
)
from fantadamus.engine import constants
from fantadamus.engine.recalibrate import ScorelineFit, ScoreRow
from tests.acceptance.scoreline.test_fit import kickoff
from tests.cameos_rows import flat
from tests.scoreline_rows import page_rows, starts

AT = dt.datetime(2026, 11, 10, 8, tzinfo=dt.UTC)
WHERE = "where it wasn't fitted"


@pytest.fixture
def values(monkeypatch: pytest.MonkeyPatch) -> None:
    """Today's values, set apart from each other so that one can't stand in for another."""
    for name, value in {
        "CONCEDED_VOTE_D": 0.3,
        "SCORED_VOTE_D": 0.1,
        "CONCEDED_VOTE_C": 0.0,
        "SCORED_VOTE_C": 0.0,
        "CONCEDED_VOTE_A": 0.0,
        "SCORED_VOTE_A": 0.0,
        "KEEPER_BETA": 0.35,
        "FIXTURE_EFFECT": 0.3,
    }.items():
        monkeypatch.setattr(constants, name, value)


def test_the_rows_kept_from_the_page() -> None:
    """The Fantacalcio.it desk's ratings only, once each; nothing from a match missing either side's goals,
    and nothing for a role outside Classic's four."""
    scored = page_rows(5, home_goals=2, away_goals=1, at=AT)
    odd = scored[0].model_copy(update={"role": "Por", "name": "SETTE A."})
    rows = [
        *scored,
        odd,
        *page_rows(6, home_goals=2, away_goals=None, at=AT),
        *page_rows(7, home_goals=None, away_goals=1, at=AT),
    ]
    kept = sorted((row.round, row.player, row.rating) for row in scoreline_rows(rows))
    assert kept == [(5, "alfa|DUE A.", 6.0), (5, "alfa|UNO A.", 6.0), (5, "beta|TRE B.", 6.0)]


def _start(player: str, conceded: int, scored: int, rating: float) -> ScoreRow:
    return ScoreRow(round=1, role="D", player=player, rating=rating, conceded=conceded, scored=scored)


def test_a_held_out_error_by_hand() -> None:
    """Trained on two starts (rating 6.2, one goal each way on average), at 0.3 and 0.1 a goal: the held-out
    starts miss by 0.1 each; a player not seen in training counts for nothing, wherever he's listed."""
    train = [_start("p", 0, 1, 6.5), _start("p", 2, 1, 5.9)]
    test = [_start("q", 1, 1, 6.0), _start("p", 1, 2, 6.4), _start("p", 3, 0, 5.6)]
    error, count = _deviation_error(train, test, (0.3, 0.1))
    # 6.4 - 6.2 - (0.1 x 1) = 0.1; 5.6 - 6.2 - (-0.3 x 2 - 0.1 x 1) = 0.1
    assert error == pytest.approx(0.01)
    assert count == 2
    nothing, none = _deviation_error(train, [_start("q", 1, 1, 6.0)], (0.3, 0.1))
    assert math.isnan(nothing)
    assert none == 0


def test_the_decisions_edges() -> None:
    better = [RatingFold(held_out="round 1", count=5, before=0.5, after=0.4)]
    exactly = _decided_error("defenders", 100, 100, better, before_kickoff=True)
    assert (exactly.proposed, exactly.why) == (True, "it improves wherever it was held out, before kickoff")
    held_out = _decided_error("defenders", 100, 100, better, before_kickoff=False)
    assert held_out.why == "it improves wherever it was held out"
    unchecked = _decided_error("defenders", 100, 100, [], before_kickoff=False)
    assert (unchecked.proposed, unchecked.why) == (False, f"nothing to check it on {WHERE}")
    level = [RatingFold(held_out="round 2", count=5, before=0.4, after=0.4)]
    no_better = _decided_error("defenders", 100, 100, level, before_kickoff=False)
    assert (no_better.proposed, no_better.why) == (False, f"it doesn't improve {WHERE}: round 2")


VOTE = KickoffVote(
    round=9,
    role="D",
    rating=6.3,
    rated=10,
    average=6.6,
    p_win=0.5,
    p_loss=0.2,
    team_xg=1.8,
    opponent_xg=0.9,
    club_scored=1.4,
    club_conceded=1.2,
    league=1.3,
)


@pytest.mark.usefixtures("values")
def test_a_vote_at_kickoff_by_hand() -> None:
    w = 10 / (10 + constants.VOTE_WEIGHT)
    term = -0.3 * ((0.9 - 1.3) - w * (1.2 - 1.3)) + 0.1 * ((1.8 - 1.3) - w * (1.4 - 1.3))
    form = w * (6.6 - constants.VOTE_BASELINE)
    assert _vote(VOTE, (0.3, 0.1), fixture=False) == pytest.approx(constants.VOTE_BASELINE + form + term)
    fixture = 0.3 * (0.5 - 0.2)
    assert _vote(VOTE, (0.3, 0.1), fixture=True) == pytest.approx(
        constants.VOTE_BASELINE + form + term + fixture
    )


@pytest.mark.usefixtures("values")
def test_the_check_before_kickoff_by_hand() -> None:
    """A round with no fit held out for it is checked on the fit of every row; here none, so today's values,
    without the fixture term, against today's with it: each a mean of squared errors."""
    other = VOTE.model_copy(update={"rating": 5.8, "p_win": 0.2, "p_loss": 0.5})
    (fold,) = _before_kickoff([], {}, [VOTE, other], "D")
    today = [(vote.rating - _vote(vote, (0.3, 0.1), fixture=True)) ** 2 for vote in (VOTE, other)]
    new = [(vote.rating - _vote(vote, (0.3, 0.1), fixture=False)) ** 2 for vote in (VOTE, other)]
    assert (fold.held_out, fold.count) == ("before kickoff, round 9", 2)
    assert fold.before == pytest.approx((today[0] + today[1]) / 2)
    assert fold.after == pytest.approx((new[0] + new[1]) / 2)


@pytest.mark.usefixtures("values")
def test_a_roles_values_or_todays() -> None:
    nothing = ScorelineFit(slopes=[], missing=[])
    assert _values(nothing, "D") == (0.3, 0.1)
    assert _values(nothing, "P") == (0.35, 0.0)


@pytest.mark.usefixtures("values")
def test_before_kickoff_is_said_only_when_checked() -> None:
    rows = starts(range(1, 5), 6, noisy=False)
    plain = {check.name: check for check in check_scoreline(rows, minimum=1)}
    assert plain["defenders"].why == "it improves wherever it was held out"
    # Votes from a round the rows don't hold: checked on the fit of every row.
    checked = {
        check.name: check
        for check in check_scoreline(rows, kickoff=kickoff(9, follows_the_score=True), minimum=1)
    }
    assert checked["defenders"].why == "it improves wherever it was held out, before kickoff"


@pytest.mark.usefixtures("values")
def test_keeper_beta_waits_for_its_check() -> None:
    """Fitted but short of its minimum sample: listed with its fit, and today's value kept."""
    listed, _ = scoreline_proposed(starts(range(1, 5), 6, noisy=False), [])
    beta = next(value for value in listed if value.name == "KEEPER_BETA")
    assert beta.slope is not None
    assert not beta.check.proposed
    assert (beta.old, beta.new) == (0.35, 0.35)


@pytest.mark.usefixtures("values")
def test_the_proposal_as_it_prints() -> None:
    """Forwards without a start: their values listed at today's, with the set's beside them."""
    rows = [row for row in starts(range(1, 5), 6, noisy=False) if row.role != "A"]
    made = dt.datetime(2026, 12, 1, 18, 0, tzinfo=dt.UTC)
    proposal = propose({11: [flat(11, 0, 1, rated=True)]}, [], [], made_at=made, scorelines=rows, kickoff=[])
    lines = render_proposal(proposal).splitlines()
    assert lines[0].startswith("Recalibration proposal, 2026-12-01 18:00 UTC")
    heading = lines.index("The vote follows the score (mvp-scoreline)")
    assert lines[heading - 1] == ""
    assert lines[heading + 1] == (
        "Each role on its own: a role whose values are approved drops the fixture term, and the others "
        "keep FIXTURE_EFFECT; KEEPER_BETA on its own."
    )
    forwards = lines.index("CONCEDED_VOTE_A: not proposed: below its minimum sample: 72 of 1500")
    assert lines[forwards + 1] == "  today: 0.000; with the set: 0.000"
    assert isinstance(proposal.scoreline[0].check, ErrorCheck)
