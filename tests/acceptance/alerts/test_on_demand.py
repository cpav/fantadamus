"""mvp-online task 11 (R6.3): an official lineup that an answer's own read stored still alerts at the next
scheduled run, which finds nothing new itself."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest

from fantadamus.advice.alerts import NEWS_LOOK_BACK, recent_news
from tests.alerts_harness import IN_WINDOW, Shown, benchable, check, collect_officials, told_after_officials
from tests.lineup_harness import a_round

pytestmark = pytest.mark.anyio


async def test_news_another_run_stored_is_sent_once(tmp_path: Path) -> None:
    async with a_round(tmp_path) as here:
        benched = benchable(await told_after_officials(here))["name"]
        collect_officials(here, IN_WINDOW, benched=[benched])  # someone's question, not the schedule
        here.clock.now = IN_WINDOW + dt.timedelta(minutes=12)
        assert recent_news(here.store, here.clock())
        shown = Shown()
        assert check(here, None, shown).outcome == "nothing new"  # the schedule's own run stored nothing
        assert check(here, None, shown, recent=True).outcome == "sent"
        assert check(here, None, shown, recent=True).outcome == "unchanged"  # checked again, not sent again
        assert len(shown.sent) == 1
        assert benched in shown.sent[0][2]
        assert not recent_news(here.store, IN_WINDOW + NEWS_LOOK_BACK + dt.timedelta(minutes=5))
