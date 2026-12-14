"""mvp-app R5.4 (design C9): each fact's bronze folder and table take its name, and the collection log's runs
from before count under the new names."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

from fantadamus.domains.registry import FACT_NAMES
from fantadamus.domains.tables import DOMAINS
from fantadamus.lake.collect_log import CollectLog
from fantadamus.web.collector import CollectReport, PageReport

SECOND = {"outlet_lineups", "season_stats"}
"""The second domain of a fact: the outlets' probable lineups, and the statistics page's season figures."""


def test_each_domain_has_one_name() -> None:
    for domain in DOMAINS:
        assert domain.source == domain.table.name, domain.source
        assert domain.source in set(FACT_NAMES) | SECOND, domain.source


def test_a_run_logged_under_the_old_names_counts_under_the_new(tmp_path: Path) -> None:
    at = dt.datetime(2026, 11, 2, tzinfo=dt.UTC)
    page = PageReport(url="https://example.org/r", page="round", outcome="unchanged", fetched_at=at)
    page = page.model_copy(update={"confirmed": ["odds", "outlet_views", "fixtures"]})
    log = CollectLog(tmp_path)
    log.append(CollectReport(started_at=at, finished_at=at, round=12, pages=[page]))
    assert set(log.confirmed(at)) == {"match_odds", "outlet_lineups", "fixtures"}
