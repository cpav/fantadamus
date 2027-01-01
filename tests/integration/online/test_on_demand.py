"""mvp-online R5.2 (design C3, C5): when an answer needs fresher facts, the endpoint invokes the collection
Lambda, the lake's one writer, waits, and reads the lake's copy again; busy with a scheduled run, it answers
from what's stored. `collect` and `read_page` are served only once ADR-0010 names a site."""

from __future__ import annotations

import datetime as dt
import io
import json
from pathlib import Path
from typing import Any

import pytest
from botocore.exceptions import ClientError

from fantadamus.lake.duckdb_store import LakeStore
from fantadamus.lake.s3_lake import MARKER, LakeCopy
from fantadamus.mcp import endpoint
from fantadamus.mcp.endpoint import RemoteCollector
from fantadamus.mcp.http import running
from fantadamus.web.collector import Collector, CollectReport, load_collector
from tests.aws_harness import BUCKET, aws
from tests.integration.online.test_endpoint import _tools, aws_with_a_home, calling
from tests.xy_harness import CLUBS

pytestmark = pytest.mark.anyio
NOW = dt.datetime(2026, 12, 14, 12, tzinfo=dt.UTC)


class Lambdas:
    """Stands in for the Lambda client: answers each invoke with a run, or as busy."""

    def __init__(self, s3: Any = None, *, busy: bool = False) -> None:
        self.s3, self.busy = s3, busy
        self.asked: list[dict[str, Any]] = []

    def invoke(self, **call: Any) -> dict[str, Any]:
        self.asked.append({**call, "Payload": json.loads(call["Payload"])})
        if self.busy:
            raise ClientError({"Error": {"Code": "TooManyRequestsException", "Message": "busy"}}, "Invoke")
        if self.s3 is not None:  # the collector published something
            self.s3.put_object(Bucket=BUCKET, Key="home/lake/silver/fixtures/new.parquet", Body=b"new")
            self.s3.put_object(Bucket=BUCKET, Key=f"home/lake/{MARKER}", Body=b'{"written": 2}')
        report = CollectReport(started_at=NOW, finished_at=NOW, round=None, pages=[])
        return {"StatusCode": 200, "Payload": io.BytesIO(report.model_dump_json().encode())}


def _remote(lambdas: Lambdas, copy: LakeCopy, lake: Path) -> RemoteCollector:
    local = Collector(
        fetcher=endpoint._never,
        lake=LakeStore(lake),
        clubs=CLUBS,
        config=load_collector(),
        allowed_hosts=("fantacalcio-online.com",),
        clock=lambda: NOW,
    )
    return RemoteCollector(lambdas, "fantadamus-collect", local, copy, lambda: NOW)


def test_an_answer_invokes_the_collector_and_reads_what_it_published(tmp_path: Path) -> None:
    with aws() as s3:
        s3.put_object(Bucket=BUCKET, Key=f"home/lake/{MARKER}", Body=b'{"written": 1}')
        copy = LakeCopy(s3, BUCKET, "home/lake", tmp_path / "copy", silver_only=True)
        copy.refresh()
        lambdas = Lambdas(s3)
        remote = _remote(lambdas, copy, tmp_path / "lake")
        assert remote.reads("probable_lineups")
        report = remote.collect(facts=["probable_lineups", "match_odds"])
        assert report.pages == []
        (asked,) = lambdas.asked
        assert asked["FunctionName"] == "fantadamus-collect"
        assert asked["InvocationType"] == "RequestResponse"  # the answer waits for it
        assert asked["Payload"] == {"facts": ["match_odds", "probable_lineups"], "round": None}
        assert (tmp_path / "copy" / "silver" / "fixtures" / "new.parquet").read_bytes() == b"new"


def test_a_busy_collector_leaves_the_answer_to_what_is_stored(tmp_path: Path) -> None:
    with aws() as s3:
        copy = LakeCopy(s3, BUCKET, "home/lake", tmp_path / "copy", silver_only=True)
        report = _remote(Lambdas(busy=True), copy, tmp_path / "lake").collect(facts=["probable_lineups"])
        assert report.pages == []


async def test_collect_and_read_page_are_served_once_a_site_is_named(tmp_path: Path) -> None:
    with aws_with_a_home(tmp_path) as (s3, ssm, key, env):
        env |= {
            "FANTADAMUS_READ_FROM_AWS": "fantacalcio-online.com",
            "FANTADAMUS_COLLECTOR": "fantadamus-collect",
        }
        app = endpoint.build(env, s3, ssm, lambdas=Lambdas(s3))
        async with running(app), calling(app, key) as owner:
            names = await _tools(owner)
        assert "collect" in names
        assert "read_page" in names
