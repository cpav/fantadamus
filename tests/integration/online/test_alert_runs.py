"""mvp-online task 11 (R6.3, mvp-leagues R4.4; design C6): the alert check after each scheduled run covers the
news any run stored, an answer's included, and every check's result is in the run's log."""

from __future__ import annotations

import datetime as dt
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from fantadamus.advice import alerts as alert_check
from fantadamus.cli import lambda_collect
from fantadamus.web.fetch import Response
from tests.aws_harness import BUCKET
from tests.collect_harness import HTML, FakeTime, FakeWeb
from tests.integration.online.test_collector import NOW, ROBOTS, Topic, a_home
from tests.sources_pages import injured_page

INJURIES = "https://www.fantacalcio.it/infortunati-serie-a"
Run = Callable[[dict[str, Any], int], dict[str, Any]]
CHECKED = {"user-1": "No round's deadline is in the next day."}
"""What a check that ran says here: this home has no fixtures. One with no news to check says so instead."""


def _runs(s3: Any, env: dict[str, str]) -> Run:
    """The collection Lambda on a home with one player, minutes after `NOW`, reading the injured page only."""
    page = injured_page({"Inter": [("Rossi", "Lesione al flessore, out fino a metà gennaio.")]})
    web = FakeWeb({**ROBOTS, INJURIES: Response(200, HTML, page.encode())})
    s3.put_object(Bucket=BUCKET, Key="home/league/user-1-squads.json", Body=b'{"teams": {}}')
    env |= {"FANTADAMUS_READ_FROM_AWS": "fantacalcio.it", "FANTADAMUS_ALERTS_TOPIC": "arn:topic"}

    def run(event: dict[str, Any], minutes: int) -> dict[str, Any]:
        time, at = FakeTime(), NOW + dt.timedelta(minutes=minutes)
        return lambda_collect.run(
            event,
            env,
            s3,
            Topic(),
            clock=lambda: at,
            transport=web,
            sleep=time.sleep,
            monotonic=time.monotonic,
        )

    return run


def test_news_an_answer_collected_is_checked_at_the_next_scheduled_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with a_home(tmp_path) as (s3, env):
        run = _runs(s3, env)
        answered = run({"facts": ["injuries"]}, 0)  # a player's question: it waits for the facts, not a check
        assert [page["outcome"] for page in answered["pages"]] == ["stored"]
        assert capsys.readouterr().out == ""
        assert (
            run({"due": True}, 12)["alerts"] == CHECKED
        )  # the page unchanged: this run stored no news itself
        assert [json.loads(line) for line in capsys.readouterr().out.splitlines()] == [{"alerts": CHECKED}]
        assert run({"due": True}, 45)["alerts"] == {}  # nothing new for half an hour: no check, no line
        assert capsys.readouterr().out == ""


def test_a_failed_check_is_in_the_runs_log(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def broken(*_: Any, **__: Any) -> None:
        raise ValueError("broken")

    monkeypatch.setattr(alert_check, "check_alerts", broken)
    with a_home(tmp_path) as (s3, env):
        run = _runs(s3, env)
        run({"facts": ["injuries"]}, 0)
        run({"due": True}, 12)
    [line] = capsys.readouterr().out.splitlines()
    assert json.loads(line) == {"alerts": {"user-1": "the check failed (ValueError: broken)"}}
