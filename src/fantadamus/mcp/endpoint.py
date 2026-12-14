"""The endpoint as the Lambda runs it (mvp-online design C4, C5): the app, built once per container from its
environment, served by `uvicorn` through the Lambda Web Adapter.

- The home is on S3 (`FANTADAMUS_BUCKET`, under `FANTADAMUS_PREFIX`, `home` by default): the private files
  through `S3Files`, the lake through its copy in `/tmp`, which each request refreshes if the collector has
  written since.
- The players' keys are the hashes under `/fantadamus/keys` in SSM (ADR-0009).
- No page is read from AWS until ADR-0010's result names its site in `FANTADAMUS_READ_FROM_AWS` (R5.1). Until
  then the application has no collector and no page reader, so `collect` and `read_page` aren't served, and a
  missing fact goes into the refresh plan, for Claude to read in its own app. After, an answer that needs
  fresher facts invokes the collection Lambda (`FANTADAMUS_COLLECTOR`), the lake's one writer, and `read_page`
  reads the named sites only. Calibration is the collector's (design C5).

Run: `uvicorn --factory fantadamus.mcp.endpoint:app`.
"""

from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from botocore.exceptions import ClientError

from fantadamus.advice.advisor import load_reading_list
from fantadamus.advice.app import READ_PAGE_BLOCK, Config, build_app
from fantadamus.advice.pages import PageReader
from fantadamus.core.clock import Clock, utc_now
from fantadamus.core.clubs import Clubs
from fantadamus.lake.home import Stores
from fantadamus.lake.s3_lake import LakeCopy
from fantadamus.mcp.http import ASGIApp, Receive, Scope, Send, http_app, user_of
from fantadamus.mcp.keys import PATH, Keys, ssm_hashes
from fantadamus.mcp.server import AdvisorServer, load_allowed_hosts, load_instructions
from fantadamus.mcp.tools import register_tools
from fantadamus.web.collector import Collector, CollectReport, load_collector
from fantadamus.web.fetch import Fetcher

ROOT = Path(__file__).resolve().parents[3]
LAKE_COPY = Path(tempfile.gettempdir()) / "home" / "lake"
"""On the Lambda, `/tmp`: its own disk, private to its container."""


def sites(env: Mapping[str, str], approved: Sequence[str]) -> tuple[str, ...]:
    """The approved sites ADR-0010 lets Fantadamus read from AWS: none until its result names them."""
    named = {host.strip() for host in env.get("FANTADAMUS_READ_FROM_AWS", "").split(",") if host.strip()}
    return tuple(host for host in approved if host in named)


def _never() -> Fetcher:
    raise AssertionError("the endpoint reads no page itself: the collection Lambda does")


@dataclass
class RemoteCollector:
    """The endpoint's collector: the collection Lambda, invoked and waited for, then the lake's copy refreshed
    (design C3, C5). Busy with a scheduled run, or failing, it gives a run with no pages, and the answer uses
    what's stored, with its refresh plan."""

    client: Any
    function: str
    local: Collector
    """Which facts the pages carry; it fetches nothing."""
    copy: LakeCopy
    clock: Clock

    def reads(self, fact: str) -> bool:
        return self.local.reads(fact)

    def collect(self, round: int | None = None, facts: Collection[str] | None = None) -> CollectReport:
        event = json.dumps({"facts": sorted(facts or []), "round": round}).encode("utf-8")
        try:
            answer = self.client.invoke(
                FunctionName=self.function, InvocationType="RequestResponse", Payload=event
            )
        except ClientError as error:
            if error.response["Error"]["Code"] != "TooManyRequestsException":
                raise
            answer = None
        if answer is None or answer.get("FunctionError"):
            now = self.clock()
            return CollectReport(started_at=now, finished_at=now, round=round, pages=[])
        report = CollectReport.model_validate_json(answer["Payload"].read())
        self.copy.refresh()
        return report


def refreshing(app: ASGIApp, copy: LakeCopy) -> ASGIApp:
    """`app`, with the lake's copy brought up to date before each request: one small read when nothing
    changed (design C3)."""

    async def refreshed(scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            copy.refresh()
        await app(scope, receive, send)

    return refreshed


def build(env: Mapping[str, str], s3: Any, ssm: Any, clock: Clock = utc_now, lambdas: Any = None) -> ASGIApp:
    bucket, prefix = env["FANTADAMUS_BUCKET"], env.get("FANTADAMUS_PREFIX", "home")
    root = Path(env.get("FANTADAMUS_ROOT", str(ROOT)))  # where config/ and docs/ are, in the zip on AWS
    copy = LakeCopy(s3, bucket, f"{prefix}/lake", Path(env.get("FANTADAMUS_LAKE_COPY", str(LAKE_COPY))))
    copy.refresh()
    stores = Stores.online(s3, bucket, prefix, copy.local)
    hosts = load_allowed_hosts(root / "config" / "sources.toml")
    clubs = Clubs.from_toml((root / "config" / "clubs.toml").read_text(encoding="utf-8"))
    reading = root / "config" / "reading_list.toml"
    config = Config(hosts, clubs, load_reading_list(reading), load_collector(reading))
    named = sites(env, hosts)
    collector: RemoteCollector | None = None
    pages: PageReader | None = None
    if named and env.get("FANTADAMUS_COLLECTOR") and lambdas is not None:
        local = Collector(
            fetcher=_never,
            lake=stores.lake,
            clubs=clubs,
            config=config.collector,
            allowed_hosts=named,
            clock=clock,
        )
        collector = RemoteCollector(lambdas, env["FANTADAMUS_COLLECTOR"], local, copy, clock)
        fetcher = Fetcher(
            allowed_hosts=named, clock=clock, robots_cache=stores.robots, block_for=READ_PAGE_BLOCK
        )
        pages = PageReader(config.reading, fetcher)
    application = build_app(
        stores,
        config,
        clock,
        transport=None,
        collector=collector,
        collect_log=stores.collect_log,
        pages=pages,
        calibrating=False,
    )
    keys = Keys(load=ssm_hashes(ssm, env.get("FANTADAMUS_KEYS_PATH", PATH)), clock=clock)
    server = AdvisorServer(
        name="fantadamus", instructions=load_instructions(root / "docs" / "agent-prompt.md")
    )
    register_tools(server, application, user_of(keys))
    return refreshing(http_app(server, keys, public=True), copy)


def app() -> ASGIApp:
    """The Lambda's app, as `uvicorn --factory` asks for it."""
    import boto3

    return build(os.environ, boto3.client("s3"), boto3.client("ssm"), lambdas=boto3.client("lambda"))
