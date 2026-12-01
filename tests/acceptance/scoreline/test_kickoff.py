"""mvp-scoreline AT-7 (R3.4, R3.5): the check before kickoff takes each rated starter of a scored round as the
model saw him at his match's kickoff, from stored facts only."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.acceptance.recalibrate.test_sets import _scored
from tests.lineup_harness import a_round

pytestmark = [pytest.mark.anyio, pytest.mark.usefixtures("start_values")]


async def test_at7_kickoff_votes_from_stored_facts(tmp_path: Path) -> None:
    """The synthetic round's statistics reads give no round rating, so its set is given one for each starter:
    every started outfield player comes back with it, his season figures, his club's table and his match's
    odds as they stood at kickoff. Keepers, the unrated and a round without a set give nothing; no page is
    read."""
    async with a_round(tmp_path) as here:
        await _scored(here)
        kept = here.scores.calibration_set(10)
        assert kept is not None
        ratings = {
            row.player_id: 5.5 + (row.player_id % 5) / 4 for row in kept.rows if row.outcome.started is True
        }
        rows = [row.model_copy(update={"rating": ratings.get(row.player_id)}) for row in kept.rows]
        here.scores.keep_set(kept.model_copy(update={"rows": rows}))
        asked = len(here.web.calls)
        votes = here.calibrator.kickoff_votes(10)
        assert len(here.web.calls) == asked, "it reads no page"
        assert here.calibrator.kickoff_votes(11) == [], "a round without a set gives nothing"
    outfield = [row for row in rows if row.rating is not None and row.role in ("D", "C", "A")]
    assert len(votes) == len(outfield) > 0
    assert sorted(vote.rating for vote in votes) == sorted(
        row.rating for row in outfield if row.rating is not None
    )
    assert all(vote.round == 10 and vote.role in ("D", "C", "A") for vote in votes)
    assert all(vote.club_conceded is not None and vote.club_scored is not None for vote in votes)
    assert all(vote.league > 0 and 0 <= vote.p_win <= 1 and 0 <= vote.p_loss <= 1 for vote in votes)
