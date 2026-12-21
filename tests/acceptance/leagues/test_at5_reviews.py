"""AT-5: reviews of the same round in two leagues use their own rules and lineups, each league has its own
season record, and each league's override is counted once (mvp-leagues R4.1, R4.2, R4.5)."""

from __future__ import annotations

from pathlib import Path

import pytest

from fantadamus.domains.calibration import final_overrides
from fantadamus.domains.review import record
from fantadamus.lake.review_log import ReviewLog
from fantadamus.league.squads import MINE
from tests.leagues_harness import call, two_leagues
from tests.lineup_harness import AFTER_THE_ROUND, a_round, finished

pytestmark = pytest.mark.anyio


async def test_at5_reviews_records_and_overrides_per_league(tmp_path: Path) -> None:
    async with a_round(tmp_path) as here:
        await two_leagues(here, goal=4.5)
        first = (await here.ask(league="Lega Uno"))["lineup"]
        dropped = first["starters"][-1]["name"]
        for league in ("Lega Uno", "Lega Due", "Lega Due"):  # Lega Due's override asked twice
            assert (await here.ask(league=league, leave_out=[dropped]))["status"] == "lineup"
        finished(here)
        one = await call(here, "review_round", {"round": 10, "league": "Lega Uno", "as_advised": True})
        two = await call(here, "review_round", {"round": 10, "league": "Lega Due", "as_advised": True})
        decisions = here.log.read()
        reviews = ReviewLog(Path(here.store.root) / "reviews").read()
    assert (one["status"], two["status"]) == ("review", "review")
    assert (one["league"], two["league"]) == ("Lega Uno", "Lega Due")
    assert one["review"] != two["review"]  # each under its own rules
    assert sorted(review.user for review in reviews) == ["user-1", "user-1--2"]
    assert record(reviews, user="user-1", team=MINE).rounds == 1
    assert record(reviews, user="user-1--2", team=MINE).rounds == 1
    assert len(final_overrides(decisions, 10, AFTER_THE_ROUND, MINE)) == 2
