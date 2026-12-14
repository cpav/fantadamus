"""mvp-app AT-6 (R5.1, R5.2, R5.5; design C7): the freshness, the schedule, the collector, the submit tools,
the `collect` tool and the command line all take their facts and pages from the registry."""

from __future__ import annotations

import argparse
import dataclasses
import datetime as dt
import inspect
from pathlib import Path
from typing import get_args

import pytest

from fantadamus.cli import __main__ as cli
from fantadamus.domains import freshness
from fantadamus.domains.registry import FACT_NAMES, FACTS, PAGES, SUBMITS, PageKind, facts_of
from fantadamus.lake.duckdb_store import LakeStore
from fantadamus.web import cadence, collector
from fantadamus.web.collector import CollectFact, CollectorConfig
from fantadamus.web.fetch import Fetcher
from fantadamus.web.readers import (
    fcit_stats,
    fcit_table,
    fcit_takers,
    fcit_unavailable,
    fco,
    fco_ratings,
    wiki_fixtures,
)
from tests.collect_harness import round_collector
from tests.xy_harness import CLUBS

NOW = dt.datetime(2026, 12, 13, 12, tzinfo=dt.UTC)


def test_at6_the_page_kinds_are_the_registrys() -> None:
    assert set(get_args(PageKind)) == {page.kind for page in PAGES}
    assert set(collector._READING) == {page.kind for page in PAGES} - {"finished_round"}


def test_at6_the_collector_takes_its_facts_and_pages_from_it() -> None:
    assert collector.FACTS == FACT_NAMES
    assert {page.kind: facts_of(page.kind) for page in PAGES} == collector.PAGE_FACTS
    assert list(collector.PAGE_NAMES.values()) == [page.name for page in PAGES if page.name is not None]
    assert all(collector.page_of(fact.name) == fact.page for fact in FACTS)


def test_at6_the_freshness_and_the_schedule_take_theirs() -> None:
    hours = {fact.name: fact.fresh_hours for fact in FACTS if fact.fresh_hours is not None}
    assert set(get_args(freshness.Fact)) == set(hours)
    for name in get_args(freshness.Fact):
        assert freshness.target(name, as_of=NOW, kickoff=None) == dt.timedelta(hours=hours[name])
    assert cadence.SCHEDULED == FACT_NAMES
    assert {fact.name: fact.cadence.always for fact in FACTS if fact.cadence.always} == cadence._ALWAYS
    assert {fact.name: fact.cadence.every for fact in FACTS if fact.cadence.every} == cadence._EVERY
    assert {page.kind: page.on_demand_every for page in PAGES} == cadence._ON_DEMAND_EVERY


def test_at6_the_tools_and_the_command_line_offer_them() -> None:
    assert get_args(CollectFact) == FACT_NAMES
    parser = cli._parser()
    commands = next(action for action in parser._actions if isinstance(action, argparse._SubParsersAction))
    fact = next(
        action for action in commands.choices["collect"]._actions if "--fact" in action.option_strings
    )
    assert tuple(fact.choices or ()) == FACT_NAMES
    assert {spec.fact for spec in SUBMITS} <= set(FACT_NAMES)


def _no_page() -> Fetcher:
    raise AssertionError("no page is read")


def test_at6_the_collect_tool_and_the_collector_cant_disagree(tmp_path: Path) -> None:
    every = CollectorConfig(
        current_round="https://example.org/now",
        round="https://example.org/{round}",
        statistics="https://example.org/s",
        takers="https://example.org/t",
        table="https://example.org/table",
        other_competitions=["https://en.wikipedia.org/wiki/2026%E2%80%9327_UEFA_Champions_League"],
        injuries="https://example.org/i",
        suspensions="https://example.org/b",
        ratings="https://example.org/r/{round}",
    )
    reader = collector.Collector(
        fetcher=_no_page,
        lake=LakeStore(tmp_path),
        clubs=CLUBS,
        config=every,
        allowed_hosts=(),
        clock=lambda: NOW,
    )
    assert [fact for fact in get_args(CollectFact) if not reader.reads(fact)] == []


@pytest.mark.parametrize(
    "result",
    [
        fco.RoundFacts,
        fcit_stats.StatsFacts,
        fcit_takers.TakersFacts,
        fcit_table.TableFacts,
        wiki_fixtures.OtherFixturesFacts,
        fcit_unavailable.InjuriesFacts,
        fcit_unavailable.SuspensionsFacts,
        fco_ratings.RatingsFacts,
    ],
)
def test_at6_every_reader_gives_the_same_kind_of_result(result: type) -> None:
    assert callable(getattr(result, "submissions", None))
    assert "problems" in {field.name for field in dataclasses.fields(result)}


def test_at6_the_harness_switches_every_page() -> None:
    """The test harness can switch each page on and off as the reading list can (R5.5)."""
    switches = set(inspect.signature(round_collector).parameters)
    on_or_off = {name for name in CollectorConfig.model_fields if name.endswith("_enabled")}
    assert on_or_off <= switches
