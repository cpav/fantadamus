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
from typing import Literal, Protocol

from pydantic import BaseModel, field_validator

from fantadamus.core.clock import Clock
from fantadamus.core.clubs import Clubs
from fantadamus.core.time import ROME
from fantadamus.domains.facts import (
    RefusedError,
    last_read,
    payload_hash,
    read_silver,
    submit_many,
)
from fantadamus.domains.fixtures.gold import finished_round
from fantadamus.domains.fixtures.silver import FIXTURES
from fantadamus.domains.freshness import RESTORE_AFTER
from fantadamus.domains.raters import rounds_without_scores
from fantadamus.domains.ratings.silver import MATCH_RATINGS
from fantadamus.domains.registry import FACT_NAMES, PAGES, facts_of
from fantadamus.domains.registry import FACTS as REGISTERED
from fantadamus.domains.registry import PageKind as PageKind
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
from fantadamus.web.readers import Read, Submissions, UnreadablePageError
from fantadamus.web.readers.fcit_stats import read_stats
from fantadamus.web.readers.fcit_table import read_table
from fantadamus.web.readers.fcit_takers import read_takers
from fantadamus.web.readers.fcit_unavailable import (
    read_injuries,
    read_suspensions,
)
from fantadamus.web.readers.fco import read_round
from fantadamus.web.readers.fco_ratings import read_ratings
from fantadamus.web.readers.wiki_fixtures import competition_of, read_other_fixtures

DEFAULT_READING_LIST = Path("config/reading_list.toml")
COLLECTOR = "collector"
ROUND_FACTS = facts_of("round")
"""The reading list's facts the round page carries: Claude's to read when the page can't be used."""
REFRESHED = tuple(fact for page in PAGES if page.refreshed for fact in facts_of(page.kind))
"""What a run that names no fact reads: the other pages keep to their own cadence (ADR-0007)."""
FACTS = FACT_NAMES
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
PAGE_FACTS: dict[PageKind, tuple[str, ...]] = {page.kind: facts_of(page.kind) for page in PAGES}
PAGE_NAMES: dict[PageKind, str] = {page.kind: page.name for page in PAGES if page.name is not None}
"""Each page the `collect` tool can read, named for people (mvp-fixes R2.1). A finished round's page is read
only to score the round."""


def page_of(fact: str) -> PageKind:
    """The kind of page that carries `fact`."""
    return next(spec.page for spec in REGISTERED if spec.name == fact)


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
"""`failed` is a try that got no answer from the site, which the next run tries again; `not allowed` asked
the site nothing, and isn't a read either (mvp-online task 10.6); every other outcome is the site's answer, or
a page switched off (mvp-fixes design C1, C2)."""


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


class Collects(Protocol):
    """What an answer asks of a collector: whether it reads a fact, and a run for some facts. On the Mac it's
    a `Collector`; on the endpoint, the collection Lambda behind it (mvp-online design C5)."""

    def reads(self, fact: str) -> bool: ...

    def collect(self, round: int | None = None, facts: Collection[str] | None = None) -> CollectReport: ...


class CollectReport(BaseModel):
    started_at: dt.datetime
    finished_at: dt.datetime
    round: int | None
    """The round asked for; None for the current one."""
    due: list[str] = []
    """For a scheduled run, the facts past their cadence that called for it (C7)."""
    pages: list[PageReport]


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
        return _READING[page_of(fact)].configured(self.config)

    def collect(self, round: int | None = None, facts: Collection[str] | None = None) -> CollectReport:
        """Read the pages that carry `facts`, by default the round page and, without `round`, the statistics,
        penalty-takers and table pages: round `round`'s page, or the current round's. Store what's new. One
        loop over the registry's pages, in their order (mvp-app R5.2)."""
        started = self.clock()
        wanted = set(facts) if facts is not None else set(ROUND_FACTS if round is not None else REFRESHED)
        fetcher = self.fetcher()
        reports = []
        for page in PAGES:
            reading = _READING.get(page.kind)
            if (
                reading is None
                or not wanted & set(facts_of(page.kind))
                or not reading.configured(self.config)
            ):
                continue
            for url, read in reading.pages(self, round):
                reports.append(self._page(fetcher, url, page.kind, reading.enabled(self.config), read))
        return CollectReport(started_at=started, finished_at=self.clock(), round=round, pages=reports)

    def addresses(self) -> list[tuple[str, str, Callable[[str], Read]]]:
        """Every page this collector reads, switched on, with its kind and reader: what the probe from AWS
        reads once (mvp-online design C9)."""
        found: list[tuple[str, str, Callable[[str], Read]]] = []
        for page in PAGES:
            reading = _READING.get(page.kind)
            if reading is None or not reading.configured(self.config) or not reading.enabled(self.config):
                continue
            found += [(page.kind, url, read) for url, read in reading.pages(self, None)]
        return found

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
        enabled = self.config.ratings_enabled
        return self._page(fetcher, address.format(round=round), "ratings", enabled, _ratings_reader(round))

    def collect_finished(self, round: int) -> CollectReport:
        """A finished round's page, for who really started (mvp-lineup R7.2). It's a kind of its own in the
        log, so that it doesn't count as an attempt at the current round's page."""
        started = self.clock()
        [(url, read)] = _READING["round"].pages(self, round)
        page = self._page(self.fetcher(), url, "finished_round", self.config.enabled, read)
        return CollectReport(started_at=started, finished_at=self.clock(), round=round, pages=[page])

    def _page(
        self, fetcher: Fetcher, url: str, kind: PageKind, enabled: bool, read: Callable[[str], Read]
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
        return self._store(fetched, kind, carried, facts.submissions(), facts.problems)

    def _store(
        self, fetched: Page, page: PageKind, carried: tuple[str, ...], new: Submissions, found: list[str]
    ) -> PageReport:
        """Store each kind of fact that changed since the page's last stored read (R1.4). A read older than
        `RESTORE_AFTER` doesn't count, so that an unchanged page is stored again before its facts leave an
        answer's window (mvp-confirmed R1)."""
        since = stored_since(fetched.fetched_at)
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


def stored_since(at: dt.datetime) -> dt.datetime:
    """The oldest stored read a page read at `at` is compared with: one older is stored again, unchanged or
    not (mvp-confirmed R1.1)."""
    return at - RESTORE_AFTER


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


@dataclass(frozen=True)
class _Reading:
    """How the collector reads one kind of page: whether the reading list has it, whether it's switched on,
    and each address to read with its reader (mvp-app R5.2)."""

    configured: Callable[[CollectorConfig], bool]
    enabled: Callable[[CollectorConfig], bool]
    pages: Callable[[Collector, int | None], list[tuple[str, Callable[[str], Read]]]]


def _one(address: str | None, read: Callable[[str], Read]) -> list[tuple[str, Callable[[str], Read]]]:
    return [(address, read)] if address is not None else []


def _round_pages(collector: Collector, round: int | None) -> list[tuple[str, Callable[[str], Read]]]:
    config = collector.config
    url = config.round.format(round=round) if round is not None else config.current_round
    return [(url, lambda text: read_round(text, round))]


def _injuries_pages(collector: Collector, round: int | None) -> list[tuple[str, Callable[[str], Read]]]:
    today = collector.clock().astimezone(ROME).date()
    return _one(collector.config.injuries, lambda text: read_injuries(text, today))


def _ratings_reader(round: int) -> Callable[[str], Read]:
    return lambda text: read_ratings(text, round)


def _ratings_pages(collector: Collector, round: int | None) -> list[tuple[str, Callable[[str], Read]]]:
    address = collector.config.ratings
    played = finished_round(read_silver(collector.lake, FIXTURES), collector.clock()) if address else None
    if address is None or played is None:  # the round just played; none before the first
        return []
    return [(address.format(round=played), _ratings_reader(played))]


def _other_reader(url: str) -> Callable[[str], Read]:
    competition = competition_of(url)
    return lambda text: read_other_fixtures(text, competition)


_READING: dict[PageKind, _Reading] = {
    "round": _Reading(lambda config: True, lambda config: config.enabled, _round_pages),
    "statistics": _Reading(
        lambda config: config.statistics is not None,
        lambda config: config.statistics_enabled,
        lambda collector, round: _one(collector.config.statistics, read_stats),
    ),
    "takers": _Reading(
        lambda config: config.takers is not None,
        lambda config: config.takers_enabled,
        lambda collector, round: _one(collector.config.takers, read_takers),
    ),
    "table": _Reading(
        lambda config: config.table is not None,
        lambda config: config.table_enabled,
        lambda collector, round: _one(collector.config.table, read_table),
    ),
    "other_fixtures": _Reading(
        lambda config: bool(config.other_competitions),
        lambda config: config.other_competitions_enabled,
        lambda collector, round: [(url, _other_reader(url)) for url in collector.config.other_competitions],
    ),
    "injuries": _Reading(
        lambda config: config.injuries is not None, lambda config: config.injuries_enabled, _injuries_pages
    ),
    "ratings": _Reading(
        lambda config: config.ratings is not None, lambda config: config.ratings_enabled, _ratings_pages
    ),
    "suspensions": _Reading(
        lambda config: config.suspensions is not None,
        lambda config: config.suspensions_enabled,
        lambda collector, round: _one(collector.config.suspensions, read_suspensions),
    ),
}
"""Each kind of page the collector reads in a run; a finished round's page is the round page's reading."""
