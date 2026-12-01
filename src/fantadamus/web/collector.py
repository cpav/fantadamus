"""The collector: Fantadamus reads Fantacalcio-Online's round page, Fantacalcio.it's statistics, penalty
takers, table, injured and suspended pages, Fantacalcio-Online's round ratings, and Wikipedia's pages of the
other competitions itself and stores their facts (mvp-collect design C6; R1.1, R1.4, R2.4, R2.5, R3.4;
mvp-roles design C4; mvp-lineup C13; mvp-cards C1; mvp-sources C2, C4, C6).

A run fetches each page its facts call for once, politely (C1), with one fetcher for the run, reads it with
its reader (C3.1), and stores each kind of fact with `facts.submit_many` as `collector`: the fetch time is
`captured_at`, and the odds carry the page's own update time. A kind of fact whose payloads are the same as at
the page's last stored read stores nothing new (R1.4). Each page gets its own report, which says what was
stored or why nothing was, and when the page couldn't be used names the facts Claude reads instead (R8.1).
"""

from __future__ import annotations

import datetime as dt
import tomllib
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, Protocol
from zoneinfo import ZoneInfo

from pydantic import BaseModel, field_validator

from fantadamus.core.clock import Clock
from fantadamus.core.clubs import Clubs
from fantadamus.domains.availability.silver import INJURIES, OFFICIAL_LINEUPS, OUTLET_VIEWS, SUSPENSIONS
from fantadamus.domains.calibration import finished_round
from fantadamus.domains.facts import (
    Domain,
    RefusedError,
    Submission,
    last_read,
    payload_hash,
    read_silver,
    submit_many,
)
from fantadamus.domains.fixtures.silver import FIXTURES, OTHER_FIXTURES
from fantadamus.domains.freshness import FACTS_WINDOW
from fantadamus.domains.odds.silver import ODDS
from fantadamus.domains.raters import rounds_without_scores
from fantadamus.domains.ratings.silver import MATCH_RATINGS
from fantadamus.domains.season.silver import PENALTY_TAKERS, SEASON_STATS, TEAM_SEASONS
from fantadamus.lake.duckdb_store import LakeStore
from fantadamus.web.fetch import (
    DisallowedError,
    Fetcher,
    FetchError,
    HostBlockedError,
    NotAllowedError,
    Page,
    PageMissingError,
)
from fantadamus.web.readers import UnreadablePageError
from fantadamus.web.readers.fcit_stats import StatsFacts, read_stats
from fantadamus.web.readers.fcit_table import TableFacts, read_table
from fantadamus.web.readers.fcit_takers import TakersFacts, read_takers
from fantadamus.web.readers.fcit_unavailable import (
    InjuriesFacts,
    SuspensionsFacts,
    read_injuries,
    read_suspensions,
)
from fantadamus.web.readers.fco import RoundFacts, read_round
from fantadamus.web.readers.fco_ratings import RatingsFacts, read_ratings
from fantadamus.web.readers.wiki_fixtures import OtherFixturesFacts, competition_of, read_other_fixtures

DEFAULT_READING_LIST = Path("config/reading_list.toml")
ROME = ZoneInfo("Europe/Rome")
COLLECTOR = "collector"
ROUND_FACTS = ("fixtures", "probable_lineups", "official_lineups", "match_odds")
"""The reading list's facts the round page carries: Claude's to read when the page can't be used."""
STATS_FACTS = ("player_season",)
"""And the statistics page's (mvp-roles R1.6)."""
TAKERS_FACTS = ("penalty_takers",)
"""And the penalty-takers page's (mvp-lineup R10.3)."""
TABLE_FACTS = ("team_season",)
"""And the table's (mvp-cards C1)."""
OTHER_FIXTURES_FACTS = ("other_fixtures",)
"""And the other competitions' pages (mvp-sources C2)."""
REFRESHED = ROUND_FACTS + STATS_FACTS + TAKERS_FACTS + TABLE_FACTS
"""What a run that names no fact reads: the other competitions' pages keep to their own cadence (ADR-0007)."""
INJURIES_FACTS = ("injuries",)
SUSPENSIONS_FACTS = ("suspensions",)
"""And the injured and suspended pages' (mvp-sources C4)."""
RATINGS_FACTS = ("match_ratings",)
"""And the round ratings page's, the round just played (mvp-sources C6)."""
FACTS = REFRESHED + OTHER_FIXTURES_FACTS + INJURIES_FACTS + SUSPENSIONS_FACTS + RATINGS_FACTS
CollectFact = Literal[
    "fixtures",
    "probable_lineups",
    "official_lineups",
    "match_odds",
    "player_season",
    "penalty_takers",
    "team_season",
    "other_fixtures",
    "injuries",
    "suspensions",
    "match_ratings",
]
"""A fact the collector reads, as the `collect` tool takes it: `FACTS`, in order, which a test keeps so
(mvp-fixes R2.2)."""
PageKind = Literal[
    "round",
    "statistics",
    "finished_round",
    "takers",
    "table",
    "other_fixtures",
    "injuries",
    "suspensions",
    "ratings",
]
PAGE_FACTS: dict[PageKind, tuple[str, ...]] = {
    "round": ROUND_FACTS,
    "finished_round": ROUND_FACTS,
    "statistics": STATS_FACTS,
    "takers": TAKERS_FACTS,
    "table": TABLE_FACTS,
    "other_fixtures": OTHER_FIXTURES_FACTS,
    "injuries": INJURIES_FACTS,
    "suspensions": SUSPENSIONS_FACTS,
    "ratings": RATINGS_FACTS,
}
PAGE_NAMES: dict[PageKind, str] = {
    "round": (
        "Fantacalcio-Online's round page (the fixtures, four outlets' chances of starting, the official "
        "lineups once out, and the odds)"
    ),
    "statistics": "Fantacalcio.it's statistics page (every player's season figures)",
    "takers": "Fantacalcio.it's penalty-takers page",
    "table": "Fantacalcio.it's table",
    "injuries": "Fantacalcio.it's injured players page",
    "suspensions": "Fantacalcio.it's suspended players page",
    "other_fixtures": (
        "Wikipedia's pages of the Champions, Europa and Conference Leagues and the Coppa Italia"
    ),
    "ratings": "Fantacalcio-Online's ratings of the round just played",
}
"""Each page the `collect` tool can read, named for people (mvp-fixes R2.1). A finished round's page is read
only to score the round."""


def page_of(fact: str) -> PageKind:
    """The kind of page that carries `fact`."""
    for page in ("statistics", "takers", "table", "other_fixtures", "injuries", "suspensions", "ratings"):
        if fact in PAGE_FACTS[page]:
            return page
    return "round"


Outcome = Literal[
    "stored",
    "unchanged",
    "rejected",
    "switched off",
    "not allowed",
    "disallowed",
    "blocked",
    "failed",
    "missing",
    "unreadable",
]
"""`failed` is a try that got no answer from the site, which the next run tries again; every other outcome is
the site's answer, or the collector's own setting (mvp-fixes design C1, C2)."""
Submissions = dict[Domain[Any, Any], list[Submission[Any]]]


class CollectorConfig(BaseModel):
    """The `[collector]` table in `config/reading_list.toml`: where the pages are, and if each is read."""

    enabled: bool = True
    """Whether the round page is read."""
    current_round: str
    round: str
    """The address of round n, with `{round}` for n."""
    statistics: str | None = None
    """The statistics page; None reads none (mvp-roles R1.1)."""
    statistics_enabled: bool = True
    takers: str | None = None
    """The penalty-takers page; None reads none (mvp-lineup R10.3)."""
    takers_enabled: bool = True
    table: str | None = None
    """The table; None reads none, and Claude submits it (mvp-cards C1)."""
    table_enabled: bool = True
    other_competitions: list[str] = []
    """Wikipedia's pages of the other competitions, as raw wikitext, each naming its competition (mvp-sources
    C2, ADR-0007)."""
    other_competitions_enabled: bool = True
    injuries: str | None = None
    """Fantacalcio.it's injured page (mvp-sources C4)."""
    injuries_enabled: bool = True
    suspensions: str | None = None
    """Fantacalcio.it's suspended-and-diffidati page (mvp-sources C4)."""
    suspensions_enabled: bool = True
    ratings: str | None = None
    """Fantacalcio-Online's round ratings page, with `{round}` for n (mvp-sources C6)."""
    ratings_enabled: bool = True

    @field_validator("other_competitions")
    @classmethod
    def _each_names_its_competition(cls, urls: list[str]) -> list[str]:
        for url in urls:
            competition_of(url)
        return urls


def load_collector(path: Path = DEFAULT_READING_LIST) -> CollectorConfig:
    return CollectorConfig.model_validate(tomllib.loads(path.read_text(encoding="utf-8"))["collector"])


class PageReport(BaseModel):
    url: str
    page: PageKind = "round"
    """Which page this is; lines logged before the statistics page was read are the round page's."""
    outcome: Outcome
    reason: str | None = None
    fetched_at: dt.datetime | None = None
    stored: dict[str, int] = {}
    """Silver rows stored, per table; a kind of fact left unchanged isn't listed."""
    confirmed: list[str] = []
    """Tables whose facts the page stated as at its last stored read: confirmed now, stored before (R1.5)."""
    problems: list[str] = []
    """Payloads left out, and why."""
    for_claude: list[str] = []
    """The facts Claude reads instead, when the page couldn't be used."""


class CollectReport(BaseModel):
    started_at: dt.datetime
    finished_at: dt.datetime
    round: int | None
    """The round asked for; None for the current one."""
    due: list[str] = []
    """For a scheduled run, the facts past their cadence that called for it (C7)."""
    pages: list[PageReport]


def submissions(facts: RoundFacts) -> Submissions:
    """Each kind of fact the round page gave, ready to store."""
    return {
        FIXTURES: [Submission(facts.fixtures)],
        ODDS: [Submission(odds.payload, odds.published_at) for odds in facts.odds],
        OUTLET_VIEWS: [Submission(view) for view in facts.outlets],
        OFFICIAL_LINEUPS: [Submission(official) for official in facts.officials],
    }


def season_submissions(facts: StatsFacts) -> Submissions:
    """The statistics page's one read, ready to store (mvp-roles C1)."""
    return {SEASON_STATS: [Submission(facts.payload)]}


def takers_submissions(facts: TakersFacts) -> Submissions:
    """The penalty-takers page's one read, ready to store (mvp-lineup C13)."""
    return {PENALTY_TAKERS: [Submission(facts.payload)]}


def table_submissions(facts: TableFacts) -> Submissions:
    """The table's one read, ready to store (mvp-cards C1)."""
    return {TEAM_SEASONS: [Submission(facts.payload)]}


def other_fixtures_submissions(facts: OtherFixturesFacts) -> Submissions:
    """A competition's page, ready to store (mvp-sources C2)."""
    return {OTHER_FIXTURES: [Submission(facts.payload)]}


def injuries_submissions(facts: InjuriesFacts) -> Submissions:
    """The injured page's one read, ready to store (mvp-sources C4)."""
    return {INJURIES: [Submission(facts.payload)]}


def suspensions_submissions(facts: SuspensionsFacts) -> Submissions:
    """The suspended page's one read, ready to store (mvp-sources C4)."""
    return {SUSPENSIONS: [Submission(facts.payload)]}


def ratings_submissions(facts: RatingsFacts) -> Submissions:
    """A round's ratings page, ready to store (mvp-sources C6)."""
    return {MATCH_RATINGS: [Submission(facts.payload)]}


class _Read(Protocol):
    """What a reader gives: the facts it found, and what it left out."""

    @property
    def problems(self) -> list[str]: ...


def to_store(new: Submissions, last: Mapping[str, set[str]]) -> Submissions:
    """The kinds of fact whose payloads differ from the page's last stored read (`last`, content hashes by
    domain source): the rest would store nothing new."""
    return {
        domain: items
        for domain, items in new.items()
        if items and {payload_hash(item.payload) for item in items} != last.get(domain.source, set())
    }


def _outcome(error: FetchError) -> Outcome:
    if isinstance(error, NotAllowedError):
        return "not allowed"
    if isinstance(error, DisallowedError):
        return "disallowed"
    if isinstance(error, HostBlockedError):
        return "blocked"
    if isinstance(error, PageMissingError):
        return "missing"
    return "failed"


@dataclass(frozen=True)
class Collector:
    fetcher: Callable[[], Fetcher]
    """A new fetcher for each run: a host that blocks is stopped for that run only (R2.3)."""
    lake: LakeStore
    clubs: Clubs
    config: CollectorConfig
    allowed_hosts: tuple[str, ...]
    clock: Clock

    def reads(self, fact: str) -> bool:
        """Whether a page this collector reads carries `fact`."""
        return (
            fact in ROUND_FACTS
            or (fact in STATS_FACTS and self.config.statistics is not None)
            or (fact in TAKERS_FACTS and self.config.takers is not None)
            or (fact in TABLE_FACTS and self.config.table is not None)
            or (fact in OTHER_FIXTURES_FACTS and bool(self.config.other_competitions))
            or (fact in INJURIES_FACTS and self.config.injuries is not None)
            or (fact in SUSPENSIONS_FACTS and self.config.suspensions is not None)
            or (fact in RATINGS_FACTS and self.config.ratings is not None)
        )

    def collect(self, round: int | None = None, facts: Collection[str] | None = None) -> CollectReport:
        """Read the pages that carry `facts`, by default the round page and, without `round`, the statistics,
        penalty-takers and table pages: round `round`'s page, or the current round's. Store what's new."""
        started = self.clock()
        wanted = set(facts) if facts is not None else set(ROUND_FACTS if round is not None else REFRESHED)
        fetcher = self.fetcher()
        reports = []
        if wanted & set(ROUND_FACTS):
            reports.append(self._round_page(fetcher, round))
        if wanted & set(STATS_FACTS) and self.config.statistics is not None:
            reports.append(self._statistics_page(fetcher, self.config.statistics))
        if wanted & set(TAKERS_FACTS) and self.config.takers is not None:
            reports.append(self._takers_page(fetcher, self.config.takers))
        if wanted & set(TABLE_FACTS) and self.config.table is not None:
            reports.append(self._table_page(fetcher, self.config.table))
        if wanted & set(OTHER_FIXTURES_FACTS):
            reports += [self._other_page(fetcher, url) for url in self.config.other_competitions]
        if wanted & set(INJURIES_FACTS) and self.config.injuries is not None:
            today = self.clock().astimezone(ROME).date()
            reports.append(
                self._page(
                    fetcher,
                    self.config.injuries,
                    "injuries",
                    self.config.injuries_enabled,
                    lambda text: read_injuries(text, today),
                    injuries_submissions,
                )
            )
        if wanted & set(RATINGS_FACTS) and self.config.ratings is not None:
            played = finished_round(read_silver(self.lake, FIXTURES), self.clock())
            if played is not None:  # the round just played; none before the first
                reports.append(self._ratings_page(fetcher, self.config.ratings, played))
        if wanted & set(SUSPENSIONS_FACTS) and self.config.suspensions is not None:
            reports.append(
                self._page(
                    fetcher,
                    self.config.suspensions,
                    "suspensions",
                    self.config.suspensions_enabled,
                    read_suspensions,
                    suspensions_submissions,
                )
            )
        return CollectReport(started_at=started, finished_at=self.clock(), round=round, pages=reports)

    def collect_ratings(self, round: int) -> CollectReport:
        """Round `round`'s ratings page, when the round is scored (mvp-sources C6)."""
        started = self.clock()
        address = self.config.ratings
        pages = [self._ratings_page(self.fetcher(), address, round)] if address is not None else []
        return CollectReport(started_at=started, finished_at=self.clock(), round=round, pages=pages)

    def collect_scores(self) -> list[CollectReport]:
        """Each stored round whose ratings lack a match's final score, its ratings page read once more, oldest
        first, through one fetcher so that the pages go a second apart (mvp-scoreline C5). Nothing is asked
        when every stored round has its scores, or the page isn't on the reading list."""
        address = self.config.ratings
        rounds = rounds_without_scores(read_silver(self.lake, MATCH_RATINGS)) if address is not None else []
        if address is None or not rounds:
            return []
        fetcher = self.fetcher()
        reports = []
        for round in rounds:
            started = self.clock()
            page = self._ratings_page(fetcher, address, round)
            reports.append(
                CollectReport(started_at=started, finished_at=self.clock(), round=round, pages=[page])
            )
        return reports

    def _ratings_page(self, fetcher: Fetcher, address: str, round: int) -> PageReport:
        return self._page(
            fetcher,
            address.format(round=round),
            "ratings",
            self.config.ratings_enabled,
            lambda text: read_ratings(text, round),
            ratings_submissions,
        )

    def collect_finished(self, round: int) -> CollectReport:
        """A finished round's page, for who really started (mvp-lineup R7.2). It's a kind of its own in the
        log, so that it doesn't count as an attempt at the current round's page."""
        started = self.clock()
        page = self._round_page(self.fetcher(), round, kind="finished_round")
        return CollectReport(started_at=started, finished_at=self.clock(), round=round, pages=[page])

    def _round_page(self, fetcher: Fetcher, round: int | None, *, kind: PageKind = "round") -> PageReport:
        url = self.config.round.format(round=round) if round is not None else self.config.current_round
        return self._page(
            fetcher, url, kind, self.config.enabled, lambda text: read_round(text, round), submissions
        )

    def _statistics_page(self, fetcher: Fetcher, url: str) -> PageReport:
        enabled = self.config.statistics_enabled
        return self._page(fetcher, url, "statistics", enabled, read_stats, season_submissions)

    def _takers_page(self, fetcher: Fetcher, url: str) -> PageReport:
        enabled = self.config.takers_enabled
        return self._page(fetcher, url, "takers", enabled, read_takers, takers_submissions)

    def _table_page(self, fetcher: Fetcher, url: str) -> PageReport:
        return self._page(fetcher, url, "table", self.config.table_enabled, read_table, table_submissions)

    def _other_page(self, fetcher: Fetcher, url: str) -> PageReport:
        competition = competition_of(url)
        return self._page(
            fetcher,
            url,
            "other_fixtures",
            self.config.other_competitions_enabled,
            lambda text: read_other_fixtures(text, competition),
            other_fixtures_submissions,
        )

    def _page[F: _Read](
        self,
        fetcher: Fetcher,
        url: str,
        kind: PageKind,
        enabled: bool,
        read: Callable[[str], F],
        ready: Callable[[F], Submissions],
    ) -> PageReport:
        """Read one page with its reader and store what's new; switched off, or when the page can't be used,
        its facts are Claude's."""
        carried = PAGE_FACTS[kind]
        if not enabled:
            return PageReport(url=url, page=kind, outcome="switched off", for_claude=list(carried))
        fetched = _fetch(fetcher, url, kind, carried)
        if isinstance(fetched, PageReport):
            return fetched
        try:
            facts = read(fetched.text)
        except UnreadablePageError as error:
            return _unreadable(fetched, kind, carried, error)
        return self._store(fetched, kind, carried, ready(facts), facts.problems)

    def _store(
        self, fetched: Page, page: PageKind, carried: tuple[str, ...], new: Submissions, found: list[str]
    ) -> PageReport:
        """Store each kind of fact that changed since the page's last stored read (R1.4). A read older than an
        answer's window doesn't count, so that an unchanged page's facts stay where answers look for them."""
        since = fetched.fetched_at - FACTS_WINDOW
        last = {domain.source: last_read(self.lake, domain, fetched.url, since) for domain in new}
        stored: dict[str, int] = {}
        problems = list(found)
        changed = to_store(new, last)
        try:
            for domain, items in changed.items():
                result = submit_many(
                    self.lake,
                    domain,
                    items,
                    source_url=fetched.url,
                    captured_at=fetched.fetched_at,
                    allowed_hosts=self.allowed_hosts,
                    clock=self.clock,
                    submitted_by=COLLECTOR,
                    clubs=self.clubs,
                )
                if result.receipts:
                    stored[domain.table.name] = sum(receipt.rows for receipt in result.receipts)
                problems += [f"{domain.source} {item.index}: {item.reason}" for item in result.rejections]
        except RefusedError as error:
            return PageReport(
                url=fetched.url, page=page, outcome="not allowed", reason=str(error), for_claude=list(carried)
            )
        if changed and not stored:  # something new, and every payload refused: the facts are Claude's
            return PageReport(
                url=fetched.url,
                page=page,
                outcome="rejected",
                reason="every payload was refused",
                fetched_at=fetched.fetched_at,
                problems=problems,
                for_claude=list(carried),
            )
        return PageReport(
            url=fetched.url,
            page=page,
            outcome="stored" if stored else "unchanged",
            fetched_at=fetched.fetched_at,
            stored=stored,
            confirmed=[domain.table.name for domain, items in new.items() if items and domain not in changed],
            problems=problems,
        )


def _fetch(fetcher: Fetcher, url: str, page: PageKind, carried: tuple[str, ...]) -> Page | PageReport:
    try:
        return fetcher.fetch(url)
    except FetchError as error:
        return PageReport(
            url=url, page=page, outcome=_outcome(error), reason=str(error), for_claude=list(carried)
        )


def _unreadable(
    fetched: Page, page: PageKind, carried: tuple[str, ...], error: UnreadablePageError
) -> PageReport:
    return PageReport(
        url=fetched.url,
        page=page,
        outcome="unreadable",
        reason=str(error),
        fetched_at=fetched.fetched_at,
        for_claude=list(carried),
    )
