"""mvp-online R5.1, R5.2, R5.4, R6.1 (design C5, C6, C9): the collection Lambda, on `moto` and a fake web. No
page is requested from AWS until ADR-0010's sites are named; a named site is read under ADR-0004's rules; the
probe reads each page once and stores nothing; the alerts go by SNS to their player."""

from __future__ import annotations

import contextlib
import datetime as dt
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from unittest import mock

import boto3
import pytest
from moto import mock_aws

from fantadamus.cli import lambda_collect
from fantadamus.lake.s3_lake import MARKER
from fantadamus.web.fetch import Response
from tests.aws_harness import BUCKET, FAKE, REGION
from tests.collect_harness import FakeTime, FakeWeb

NOW = dt.datetime(2026, 12, 14, 12, tzinfo=dt.UTC)
ROUND = "https://www.fantacalcio-online.com/it/serie-a/2026-2027/probabili-formazioni/ultima-giornata"
ROBOTS = {
    "https://www.fantacalcio-online.com/robots.txt": Response(200, {}, b"User-agent: *\nAllow: /\n"),
    "https://www.fantacalcio.it/robots.txt": Response(200, {}, b"User-agent: *\nAllow: /\n"),
    "https://en.wikipedia.org/robots.txt": Response(200, {}, b"User-agent: *\nAllow: /\n"),
}


@contextlib.contextmanager
def a_home(tmp_path: Path) -> Iterator[tuple[Any, dict[str, str]]]:
    with mock.patch.dict("os.environ", FAKE), mock_aws():
        s3 = boto3.client("s3", region_name=REGION)
        s3.create_bucket(Bucket=BUCKET, CreateBucketConfiguration={"LocationConstraint": REGION})
        s3.put_object(Bucket=BUCKET, Key="home/lake/layout.json", Body=b'{"version": 2}\n')
        s3.put_object(Bucket=BUCKET, Key=f"home/lake/{MARKER}", Body=b'{"written": 1}')
        yield s3, {"FANTADAMUS_BUCKET": BUCKET, "FANTADAMUS_LAKE_COPY": str(tmp_path / "lake")}


def _run(
    event: dict[str, Any], env: dict[str, str], s3: Any, web: FakeWeb, sns: Any = None
) -> dict[str, Any]:
    time = FakeTime()
    return lambda_collect.run(
        event, env, s3, sns, clock=lambda: NOW, transport=web, sleep=time.sleep, monotonic=time.monotonic
    )


def _marker(s3: Any) -> bytes:
    found: bytes = s3.get_object(Bucket=BUCKET, Key=f"home/lake/{MARKER}")["Body"].read()
    return found


def test_no_page_is_requested_from_aws_before_adr_0010_names_a_site(tmp_path: Path) -> None:
    with a_home(tmp_path) as (s3, env):
        web = FakeWeb(ROBOTS)
        ran = _run({"due": True}, env, s3, web)
        answered = _run({"facts": ["probable_lineups"]}, env, s3, web)
        assert web.calls == []
        assert ran["published"] == 0
        assert _marker(s3) == b'{"written": 1}'
        assert all(page["outcome"] != "stored" for page in answered["pages"])


@pytest.mark.parametrize("named", ["fantacalcio-online.com", "www.fantacalcio-online.com"])
def test_a_site_named_is_read_under_the_rules(tmp_path: Path, named: str) -> None:
    """Named by its approved domain or by the host the probe read (2026-12-15: the `www.` names matched
    nothing, and every run refused its own pages)."""
    with a_home(tmp_path) as (s3, env):
        web = FakeWeb({**ROBOTS, ROUND: Response(200, {"Content-Type": "text/html"}, b"<html></html>")})
        env["FANTADAMUS_READ_FROM_AWS"] = named
        answered = _run({"facts": ["probable_lineups"]}, env, s3, web)
        asked = [url for url, _, _ in web.calls]
        assert asked[0] == "https://www.fantacalcio-online.com/robots.txt"  # robots.txt first (ADR-0004)
        assert ROUND in asked
        assert all("fantacalcio.it" not in url for url in asked)  # a site not named isn't asked
        assert all(call[1]["User-Agent"].startswith("Fantadamus") for call in web.calls)
        assert answered["pages"], answered


def test_the_probe_reads_each_page_once_and_stores_nothing(tmp_path: Path) -> None:
    with a_home(tmp_path) as (s3, env):
        before = sorted(item["Key"] for item in s3.list_objects_v2(Bucket=BUCKET)["Contents"])
        web = FakeWeb(
            {**ROBOTS, ROUND: Response(200, {"Content-Type": "text/html"}, b"<html>nothing</html>")}
        )
        probed = _run({"probe": True}, env, s3, web)["probe"]
        pages = [url for url, _, _ in web.calls if not url.endswith("/robots.txt")]
        assert len(pages) == len(set(pages))  # once each
        assert ROUND in pages
        round_page = next(entry for entry in probed if entry["url"] == ROUND)
        assert round_page["status"] == 200
        assert round_page["recognised"] is False  # an empty page isn't the round page
        after = sorted(item["Key"] for item in s3.list_objects_v2(Bucket=BUCKET)["Contents"])
        assert [key for key in after if not key.startswith("home/collect/robots/")] == before


class Topic:
    def __init__(self) -> None:
        self.sent: list[dict[str, Any]] = []

    def publish(self, **message: Any) -> dict[str, str]:
        self.sent.append(message)
        return {"MessageId": "1"}


def test_an_alert_goes_to_its_player_by_sns() -> None:
    topic = Topic()
    send = lambda_collect.sns_notify(topic, "arn:aws:sns:eu-north-1:1:fantadamus-alerts", "friend")
    assert send("Lineup changed", "Round 15", "Start Rossi, not Bianchi.") is None
    (message,) = topic.sent
    assert message["MessageAttributes"] == {"user": {"DataType": "String", "StringValue": "friend"}}
    assert message["Subject"] == "Lineup changed"
    assert "Start Rossi" in message["Message"]
    assert json.dumps(message).count("friend") == 1  # the address is the subscription's, never in the message
