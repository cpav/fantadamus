"""The endpoint as the Lambda runs it (mvp-online design C4, C5): the app, built once per container from its
environment, served by `uvicorn` through the Lambda Web Adapter.

- The home is on S3 (`FANTADAMUS_BUCKET`, under `FANTADAMUS_PREFIX`, `home` by default): the private files
  through `S3Files`, the lake's silver through its copy in `/tmp`, which each request refreshes if the
  collector has written since. Nothing here reads bronze or writes the lake, and the copy refuses both (R4.8).
- The players' keys are the hashes under `/fantadamus/keys` in SSM (ADR-0009).
- No page is read from AWS until ADR-0010's result names its site in `FANTADAMUS_READ_FROM_AWS` (R5.1). Until
  then the application has no collector and no page reader, so `collect` and `read_page` aren't served, and a
  missing fact goes into the refresh plan, for Claude to read in its own app. After, an answer that needs
  fresher facts invokes the collection Lambda (`FANTADAMUS_COLLECTOR`), the lake's one writer, and `read_page`
  reads the named sites only. Calibration is the collector's (design C5).
- A fact a player's Claude submits is handed to the collection Lambda too, which stores and publishes it for
  both players: this container's copy of the lake holds only what was published (mvp-submissions).

Run: `uvicorn --factory fantadamus.mcp.endpoint:app`.
"""

from __future__ import annotations

import json
import os
import time
from collections.abc import Callable, Collection, Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from botocore.config import Config as ClientConfig
from botocore.exceptions import BotoCoreError, ClientError
from pydantic import ValidationError

from fantadamus.advice.advisor import load_reading_list
from fantadamus.advice.app import READ_PAGE_BLOCK, Config, build_app
from fantadamus.advice.pages import PageReader
from fantadamus.advice.submissions import Handled, HandOverTo, NotStoredError, Submitted
from fantadamus.core.clock import Clock, utc_now
from fantadamus.core.clubs import Clubs
from fantadamus.domains.facts import Receipt
from fantadamus.lake.home import Stores
from fantadamus.lake.s3_lake import LAKE_COPY, S3_POOL, LakeCopy
from fantadamus.mcp.http import ASGIApp, Receive, Scope, Send, http_app, user_of
from fantadamus.mcp.keys import PATH, Keys, ssm_hashes
from fantadamus.mcp.server import AdvisorServer, load_instructions
from fantadamus.mcp.tools import register_tools
from fantadamus.web.collector import Collector, CollectReport, load_collector
from fantadamus.web.fetch import Fetcher
from fantadamus.web.sites import ROOT, load_allowed_hosts, sites

BUSY_WAIT = 40.0
"""Seconds a submission waits, at most, for a collector in the middle of a run (mvp-submissions R2.1)."""
STORING = 10.0
"""Seconds kept after that wait for the store itself, by a container that was just running."""
ANSWERED_BY = 50.0
"""Seconds after its request began by which a hand-over ends, inside the function's 60. The rest is for this
module's imports, which nothing here can time, and for the answer's way back."""
PAUSE = 1.0
"""Seconds between two tries of a busy collector."""
BUSY = "Fantadamus is busy and didn't store this. Submit it again in a minute."
UNSURE = (
    "Fantadamus couldn't confirm that this was stored. Submit it again in a minute: a fact sent twice is "
    "stored once."
)
NO_STORE = "This Fantadamus can't store a submission: no collector runs for it. Go on with the facts it has."
ONE_TRY = ClientConfig(retries={"total_max_attempts": 1})
"""For submissions, the AWS client never tries again by itself: after a lost connection, its second try would
find the collector busy with the first, and a fact being stored would be said not to be."""
_STARTED = time.monotonic()
_ASKING = ThreadPoolExecutor(max_workers=4, thread_name_prefix="hand-over")


def _busy(error: ClientError) -> bool:
    return bool(error.response["Error"]["Code"] == "TooManyRequestsException")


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
            if not _busy(error):
                raise
            answer = None
        if answer is None or answer.get("FunctionError"):
            now = self.clock()
            return CollectReport(started_at=now, finished_at=now, round=round, pages=[])
        report = CollectReport.model_validate_json(answer["Payload"].read())
        self.copy.refresh()
        return report


@dataclass
class RequestTime:
    """How long the request in hand has left. A container's first request counts the container's start too:
    one that outlasts Lambda's 10 seconds is run again inside that request (mvp-submissions design C2)."""

    start_up: float = 0.0
    monotonic: Callable[[], float] = time.monotonic
    _began: float = 0.0

    def begin(self) -> None:
        self._began, self.start_up = self.monotonic() - self.start_up, 0.0

    def left(self) -> float:
        return ANSWERED_BY - (self.monotonic() - self._began)


@dataclass
class HandOver:
    """The endpoint's submissions: each handed to the collection Lambda, the lake's one writer, and waited for
    (mvp-submissions design C2). It returns only the receipt of a submission that was published. The next
    request refreshes the lake's copy, so this one doesn't."""

    client: Any
    function: str
    left: Callable[[], float]
    """The seconds the request has left for it."""
    sleep: Callable[[float], None] = time.sleep
    monotonic: Callable[[], float] = time.monotonic

    def __call__(self, submitted: Submitted) -> Receipt:
        event = json.dumps({"submit": submitted.model_dump(mode="json")}).encode("utf-8")
        began, limit = self.monotonic(), self.left()
        wait = min(BUSY_WAIT, limit - STORING)
        try:
            while (answer := self._answer(event, limit - (self.monotonic() - began))) is None:
                if self.monotonic() - began + PAUSE > wait:
                    raise NotStoredError(BUSY)
                self.sleep(PAUSE)
            handled = Handled.model_validate_json(answer)
        except (TimeoutError, BotoCoreError, ClientError, ValidationError) as error:
            # Its kind only: the function's log never holds a request's content (mvp-online design C4).
            print(json.dumps({"not confirmed": submitted.tool, "because": type(error).__name__}))
            raise NotStoredError(UNSURE) from error
        if handled.receipt is None:
            raise NotStoredError(handled.refused or UNSURE)
        return handled.receipt

    def _answer(self, event: bytes, seconds: float) -> bytes | None:
        """What the collector answered within `seconds`, None if it's busy. On a thread of its own, so that
        the limit holds whatever the client's own timeouts are."""
        return _ASKING.submit(self._invoke, event).result(timeout=max(seconds, 0))

    def _invoke(self, event: bytes) -> bytes | None:
        try:
            answer = self.client.invoke(
                FunctionName=self.function, InvocationType="RequestResponse", Payload=event
            )
        except ClientError as error:
            if _busy(error):
                return None
            raise
        said: bytes = answer["Payload"].read()
        return said


def _no_store(_submitted: Submitted) -> Receipt:
    raise NotStoredError(NO_STORE)


def refreshing(app: ASGIApp, copy: LakeCopy, request: RequestTime) -> ASGIApp:
    """`app`, with the lake's copy brought up to date before each request: one small read when nothing
    changed (design C3). A player's request, always a POST, has its time started before that; the web
    adapter's GET, which asks whether the app is ready, comes before the first and isn't one."""

    async def refreshed(scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            if scope["method"] == "POST":
                request.begin()
            copy.refresh()
        await app(scope, receive, send)

    return refreshed


def build(
    env: Mapping[str, str],
    s3: Any,
    ssm: Any,
    clock: Clock = utc_now,
    lambdas: Any = None,
    *,
    submits: Any = None,
    started: float | None = None,
) -> ASGIApp:
    """The app on `env`'s home. `submits` is the Lambda client for submissions, `lambdas` when there's none of
    their own; `started` is when this container began, by `time.monotonic`."""
    bucket, prefix = env["FANTADAMUS_BUCKET"], env.get("FANTADAMUS_PREFIX", "home")
    root = Path(env.get("FANTADAMUS_ROOT", str(ROOT)))  # where config/ and docs/ are, in the zip on AWS
    lake = Path(env.get("FANTADAMUS_LAKE_COPY", str(LAKE_COPY)))
    copy = LakeCopy(s3, bucket, f"{prefix}/lake", lake, silver_only=True)  # all an answer reads (R4.8)
    copy.refresh()
    stores = Stores.online(s3, bucket, prefix, copy)
    hosts = load_allowed_hosts(root / "config" / "sources.toml")
    clubs = Clubs.from_toml((root / "config" / "clubs.toml").read_text(encoding="utf-8"))
    reading = root / "config" / "reading_list.toml"
    config = Config(hosts, clubs, load_reading_list(reading), load_collector(reading))
    named = sites(env, hosts)
    collector: RemoteCollector | None = None
    pages: PageReader | None = None
    hand_over: HandOverTo = _no_store
    request = RequestTime()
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
        hand_over = HandOver(submits or lambdas, env["FANTADAMUS_COLLECTOR"], request.left)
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
        hand_over=hand_over,
    )
    keys = Keys(load=ssm_hashes(ssm, env.get("FANTADAMUS_KEYS_PATH", PATH)), clock=clock)
    server = AdvisorServer(
        name="fantadamus", instructions=load_instructions(root / "docs" / "agent-prompt.md")
    )
    register_tools(server, application, user_of(keys))
    served = refreshing(http_app(server, keys, public=True), copy, request)
    request.start_up = time.monotonic() - started if started is not None else 0.0
    return served


def app() -> ASGIApp:
    """The Lambda's app, as `uvicorn --factory` asks for it."""
    import boto3

    return build(
        os.environ,
        boto3.client("s3", config=S3_POOL),
        boto3.client("ssm"),
        lambdas=boto3.client("lambda"),
        submits=boto3.client("lambda", config=ONE_TRY),
        started=_STARTED,
    )
