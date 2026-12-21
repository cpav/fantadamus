"""AT-1 and AT-2 of mvp-confirmed: an unchanged page is stored again once its last stored read is a week old,
with the same facts, so that a page read daily never drops out of an answer's window (R1.1 to R1.4)."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

from fantadamus.domains.facts import read_silver
from fantadamus.domains.freshness import FACTS_WINDOW
from fantadamus.domains.season.silver import PENALTY_TAKERS
from fantadamus.lake.duckdb_store import LakeStore
from fantadamus.web.collector import Collector
from fantadamus.web.fetch import Response
from tests.collect_harness import HTML, TAKERS_ROUTE, FakeWeb, round_collector
from tests.collect_pages import takers_page
from tests.xy_harness import NOW, SetClock

BASE = "https://example.org"
PAGE = takers_page({"Alfa": ["Alfa Nove", "Alfa Dieci"], "Beta": ["Beta Nove"]})
DAY = dt.timedelta(days=1)


def _collector(tmp_path: Path, clock: SetClock) -> tuple[LakeStore, Collector]:
    store = LakeStore(tmp_path / "lake")
    routes = {
        f"{BASE}/robots.txt": Response(404, {}, b""),
        f"{BASE}{TAKERS_ROUTE}": Response(200, HTML, PAGE.encode()),
    }
    web = FakeWeb(routes)
    return store, round_collector(
        store, BASE, tmp_path / "robots", transport=web, hosts=["example.org"], clock=clock, takers=True
    )


def _read(collector: Collector, clock: SetClock, at: dt.datetime) -> str:
    clock.now = at
    [page] = collector.collect(facts=["penalty_takers"]).pages
    return page.outcome


def _facts(store: LakeStore) -> set[tuple[str, int, str]]:
    return {(row.club, row.rank, row.name) for row in read_silver(store, PENALTY_TAKERS)}


def test_at1_an_unchanged_page_is_stored_again_after_a_week(tmp_path: Path) -> None:
    clock = SetClock(NOW)
    store, collector = _collector(tmp_path, clock)
    assert _read(collector, clock, NOW) == "stored"
    first = _facts(store)
    assert _read(collector, clock, NOW + 6 * DAY) == "unchanged"
    assert _read(collector, clock, NOW + 8 * DAY) == "stored"
    assert _facts(store) == first  # the same facts, read again
    captured = sorted({row.captured_at for row in read_silver(store, PENALTY_TAKERS)})
    assert [at - NOW for at in captured] == [dt.timedelta(0), 8 * DAY]


def test_at2_a_page_read_daily_never_drops_out_of_an_answers_window(tmp_path: Path) -> None:
    clock = SetClock(NOW)
    store, collector = _collector(tmp_path, clock)
    for day in range(22):
        _read(collector, clock, NOW + day * DAY)
        just_before_the_next = NOW + day * DAY + dt.timedelta(hours=23)
        seen = read_silver(store, PENALTY_TAKERS, just_before_the_next - FACTS_WINDOW, just_before_the_next)
        assert seen, f"day {day}: the takers dropped out of the window"
