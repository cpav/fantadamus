"""mvp-scoreline AT-5 (R3.2): the rounds already played whose scores aren't stored, each read once more, in
order, at the collector's pace; and nothing read once every round has its scores."""

from __future__ import annotations

import datetime as dt
import itertools
from pathlib import Path

from fantadamus.contracts.xy.ratings import RatingsPayload
from fantadamus.core.clock import fixed_clock
from fantadamus.domains.facts import Submission, read_silver, submit_many
from fantadamus.domains.ratings.silver import MATCH_RATINGS
from fantadamus.lake.duckdb_store import LakeStore
from fantadamus.web.collector import Collector, CollectorConfig
from fantadamus.web.fetch import Fetcher, Response
from tests.collect_harness import HTML, RATINGS_ROUTE, ROUND_ROUTE, FakeTime, FakeWeb, ticking
from tests.sources_pages import Rated, ratings_page
from tests.xy_harness import CLUBS

BASE = "https://example.org"
ROBOTS = BASE + "/robots.txt"
AT = dt.datetime(2026, 11, 25, 8, tzinfo=dt.UTC)
ALFA = [
    Rated("UNO", "A", "D"),
    Rated("DUE", "A", "A", marks=(("fantaicon-gol-fatto", "1 Goal Segnato su Azione"),)),
]
BETA = [Rated("NOVE", "B", "C")]


def address(round: int) -> str:
    return BASE + RATINGS_ROUTE.format(round=round)


def stored(store: LakeStore, round: int, *, score: tuple[int, int] | None) -> None:
    """A round's ratings as read before scores were kept, or with its score."""
    players = [
        {"club": "Alfa", "name": "UNO A.", "role": "D", "ratings": [{"desk": "Fantacalcio.it", "rating": 6}]}
    ]
    match: dict[str, object] = {"home": "Alfa", "away": "Beta", "players": players}
    if score is not None:
        match |= {"home_goals": score[0], "away_goals": score[1]}
    payload = RatingsPayload.model_validate({"round": round, "matches": [match]})
    submit_many(
        store,
        MATCH_RATINGS,
        [Submission(payload)],
        source_url=address(round),
        captured_at=AT,
        allowed_hosts=["example.org"],
        clock=fixed_clock(AT),
        submitted_by="fantadamus",
        clubs=CLUBS,
    )


def a_collector(tmp_path: Path, store: LakeStore, web: FakeWeb, time: FakeTime) -> Collector:
    def fetcher() -> Fetcher:
        return Fetcher(
            allowed_hosts=["example.org"],
            clock=ticking(AT),
            monotonic=time.monotonic,
            sleep=time.sleep,
            transport=web,
            robots_cache=tmp_path / "robots",
        )

    config = CollectorConfig(
        current_round=BASE + ROUND_ROUTE,
        round=BASE + "/probabili-formazioni/{round}-giornata",
        ratings=BASE + RATINGS_ROUTE,
    )
    return Collector(
        fetcher=fetcher,
        lake=store,
        clubs=CLUBS,
        config=config,
        allowed_hosts=("example.org",),
        clock=ticking(AT),
    )


def a_site(time: FakeTime, *rounds: int) -> FakeWeb:
    pages = {
        address(round): Response(
            200, HTML, ratings_page(round, [("Alfa", "Beta", ALFA, BETA)], [(2, round)]).encode()
        )
        for round in rounds
    }
    return FakeWeb({ROBOTS: Response(404, {}, b""), **pages}, time=time)


def test_at5_each_round_once(tmp_path: Path) -> None:
    """Rounds 3 and 5 were read before scores were kept, round 4 since: 3 and then 5 are read, once each, and
    their scores are stored beside their ratings."""
    store, time = LakeStore(tmp_path / "lake"), FakeTime()
    stored(store, 3, score=None)
    stored(store, 4, score=(1, 1))
    stored(store, 5, score=None)
    web = a_site(time, 3, 4, 5)
    reports = a_collector(tmp_path, store, web, time).collect_scores()
    assert [report.round for report in reports] == [3, 5]
    assert [[page.outcome for page in report.pages] for report in reports] == [["stored"], ["stored"]]
    assert [url for url, _, _ in web.calls if url != ROBOTS] == [address(3), address(5)]
    scored = {(row.round, row.home_goals, row.away_goals) for row in read_silver(store, MATCH_RATINGS)}
    assert {(3, 2, 3), (4, 1, 1), (5, 2, 5)} <= scored


def test_at5_nothing_when_every_score_is_stored(tmp_path: Path) -> None:
    """Once every stored round has its scores, nothing is asked for: not even robots.txt."""
    store, time = LakeStore(tmp_path / "lake"), FakeTime()
    stored(store, 4, score=(1, 1))
    web = a_site(time, 4)
    assert a_collector(tmp_path, store, web, time).collect_scores() == []
    assert web.calls == []


def test_at5_politely(tmp_path: Path) -> None:
    """One fetcher for every round: robots.txt asked once, and each page a second or more after the last."""
    store, time = LakeStore(tmp_path / "lake"), FakeTime()
    for round in (1, 2, 3):
        stored(store, round, score=None)
    web = a_site(time, 1, 2, 3)
    a_collector(tmp_path, store, web, time).collect_scores()
    assert [url for url, _, _ in web.calls].count(ROBOTS) == 1
    asked = [at for url, _, at in web.calls if url != ROBOTS]
    assert len(asked) == 3
    assert all(later - earlier >= 1.0 for earlier, later in itertools.pairwise(asked))
