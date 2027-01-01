"""mvp-submissions AT-7 (R3.1, R3.2; design C5): a submitted injury is checked for alerts at the next
scheduled run, by when it was stored and not by when Claude says the page was read."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest

from fantadamus.advice.alerts import NEWS_LOOK_BACK, recent_news
from fantadamus.contracts.envelope import BronzeEnvelope
from fantadamus.core.hashing import content_sha256
from fantadamus.lake.duckdb_store import LakeStore
from tests.aws_harness import BUCKET
from tests.integration.online.test_collector import Topic, a_home
from tests.submissions_harness import NOON, ONLINE, PAGE, Collector, injury

CHECKED = {"friend": "No round's deadline is in the next day."}
"""What a check that ran says here: this home has no fixtures."""


def test_at7_submitted_news_is_checked_at_the_next_scheduled_run(tmp_path: Path) -> None:
    with a_home(tmp_path) as (s3, env):
        s3.put_object(Bucket=BUCKET, Key="home/league/friend-squads.json", Body=b'{"teams": {}}')
        collector = Collector(s3, env | {"FANTADAMUS_ALERTS_TOPIC": "arn:topic"}, tmp_path)
        given = injury(at=NOON - dt.timedelta(minutes=45)) | {"published_at": None}
        event = {"submit": {"tool": "submit_injuries", "submitted_by": "friend", **given}}
        assert set(collector.run(event, Topic())) == {"receipt", "refused"}  # the player waits for no check
        collector.now += dt.timedelta(minutes=12)
        assert collector.run({"due": True}, Topic())["alerts"] == CHECKED
        collector.now += dt.timedelta(minutes=33)
        assert collector.run({"due": True}, Topic())["alerts"] == {}


def test_at7_an_old_copy_of_the_news_isnt_checked_again(tmp_path: Path) -> None:
    """A submission found again stores nothing, so it isn't news."""
    with a_home(tmp_path) as (s3, env):
        s3.put_object(Bucket=BUCKET, Key="home/league/friend-squads.json", Body=b'{"teams": {}}')
        collector = Collector(s3, env | ONLINE | {"FANTADAMUS_ALERTS_TOPIC": "arn:topic"}, tmp_path)
        event = {"submit": {"tool": "submit_injuries", "submitted_by": "friend", **injury()}}
        collector.run(event, Topic())
        collector.env.pop("FANTADAMUS_READ_FROM_AWS")
        collector.now += dt.timedelta(hours=2)
        collector.run(event, Topic())
        assert collector.run({"due": True}, Topic())["alerts"] == {}


@pytest.mark.parametrize(
    ("source", "news"),
    [
        ("official_lineups", True),
        ("probable_lineups", True),  # an outlet's lineup, which only a player's Claude submits
        ("outlet_lineups", True),
        ("injuries", True),
        ("suspensions", True),
        ("match_odds", False),
    ],
)
def test_what_counts_as_news_and_for_how_long(tmp_path: Path, source: str, news: bool) -> None:
    lake = LakeStore(tmp_path / "lake")
    lake.append_bronze(
        BronzeEnvelope(
            source=source,
            source_url=PAGE,
            captured_at=NOON - dt.timedelta(hours=3),
            received_at=NOON,
            content_sha256=content_sha256({}),
            contract_version="1.0.0",
            submitted_by="friend",
            payload={},
        )
    )
    assert recent_news(lake, NOON) is news
    assert recent_news(lake, NOON + NEWS_LOOK_BACK) is news
    assert not recent_news(lake, NOON + NEWS_LOOK_BACK + dt.timedelta(seconds=1))
    assert not recent_news(lake, NOON - dt.timedelta(seconds=1))  # a check never sees what came later
