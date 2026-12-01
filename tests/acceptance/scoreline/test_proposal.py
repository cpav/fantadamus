"""mvp-scoreline AT-7 (R3.5): the proposal lists the set, each role's two values with `FIXTURE_EFFECT` going
to 0, and `KEEPER_BETA` on its own, each with its evidence and checks; it changes nothing."""

from __future__ import annotations

import datetime as dt

import pytest

from fantadamus.domains.recalibration import propose, render_proposal
from fantadamus.engine import constants
from tests.acceptance.scoreline.test_fit import kickoff
from tests.cameos_rows import flat
from tests.scoreline_rows import VALUES, starts

pytestmark = pytest.mark.usefixtures("start_values")

MADE = dt.datetime(2026, 12, 1, 18, 0, tzinfo=dt.UTC)
NAMES = [
    "CONCEDED_VOTE_D",
    "SCORED_VOTE_D",
    "CONCEDED_VOTE_C",
    "SCORED_VOTE_C",
    "CONCEDED_VOTE_A",
    "SCORED_VOTE_A",
    "FIXTURE_EFFECT",
    "KEEPER_BETA",
]


def test_at7_the_set_and_keeper_beta_listed() -> None:
    today = {name: getattr(constants, name) for name in NAMES}
    # 1,536 rated players whose match's score is known; forwards' ratings don't move with the score at all
    rows = starts(range(1, 9), 48, values=dict(VALUES, A=(0.0, 0.0)))
    proposal = propose(
        {11: [flat(11, 0, 1, rated=True)]},
        [],
        [],
        made_at=MADE,
        scorelines=rows,
        kickoff=[*kickoff(7, follows_the_score=True), *kickoff(8, follows_the_score=True)],
    )
    listed = {value.name: value for value in proposal.scoreline}
    assert list(listed) == NAMES
    assert (listed["FIXTURE_EFFECT"].old, listed["FIXTURE_EFFECT"].new) == (0.3, 0.0)
    assert listed["FIXTURE_EFFECT"].check.proposed, listed["FIXTURE_EFFECT"].check.why
    assert listed["CONCEDED_VOTE_D"].new == pytest.approx(0.35, abs=0.05)
    forwards = listed["CONCEDED_VOTE_A"]
    assert forwards.slope is not None, "fitted, and listed with its fit"
    assert (forwards.new, forwards.check.proposed) == (0.0, False)
    assert forwards.check.why.startswith("it doesn't improve where it wasn't fitted")
    assert listed["KEEPER_BETA"].old == 0.35
    assert listed["KEEPER_BETA"].new == pytest.approx(0.15, abs=0.05)
    assert {name: getattr(constants, name) for name in NAMES} == today, "a proposal changes nothing"

    lines = render_proposal(proposal).splitlines()
    assert "The vote follows the score (mvp-scoreline)" in lines
    assert "FIXTURE_EFFECT: proposed: it improves wherever it was held out, before kickoff" in lines
    assert any(line.startswith("  held out before kickoff, round 7: squared error ") for line in lines)
    assert any(line.startswith("CONCEDED_VOTE_D: proposed") for line in lines)


def test_at7_without_scores_nothing_is_listed() -> None:
    """A lake whose ratings have no score yet proposes nothing of this slice."""
    proposal = propose({11: [flat(11, 0, 1, rated=True)]}, [], [], made_at=MADE)
    assert proposal.scoreline == []
    assert "The vote follows the score (mvp-scoreline)" not in render_proposal(proposal).splitlines()
