"""AT-3 of mvp-confirmed, P1 (R1.3): for any reads of a never-changing page at most `RESTORE_AFTER` apart, the
newest stored read is never older than the answers' window; and every always-read cadence is within it."""

from __future__ import annotations

import datetime as dt

from hypothesis import given
from hypothesis import strategies as st

from fantadamus.domains.freshness import FACTS_WINDOW, RESTORE_AFTER
from fantadamus.domains.registry import FACTS
from fantadamus.web.collector import stored_since

HOURS = int(RESTORE_AFTER / dt.timedelta(hours=1))
START = dt.datetime(2026, 12, 1, tzinfo=dt.UTC)


@given(st.lists(st.integers(1, HOURS), min_size=1, max_size=80))
def test_p1_a_page_read_often_enough_never_drops_out(gaps: list[int]) -> None:
    stored, now = [START], START
    for gap in gaps:
        # just before the read: the newest stored read is still inside the window
        assert now + dt.timedelta(hours=gap) - stored[-1] <= FACTS_WINDOW
        now += dt.timedelta(hours=gap)
        if stored[-1] < stored_since(now):  # nothing stored since: the collector stores the page again
            stored.append(now)


def test_p1_every_always_read_cadence_is_often_enough() -> None:
    for fact in FACTS:
        always = fact.cadence.always
        assert always is None or always <= RESTORE_AFTER, fact.name
