"""The collection Lambda, `fantadamus-collect`: the lake's one writer (mvp-online design C5, C6, C9). Its copy
lists the lake's records and fetches one only when it's opened (mvp-cold-start).

- **The schedule** invokes it with `{"due": true}`. It reads the pages whose facts are due, as `collect --due`
does on the Mac, scores a finished round, publishes what it wrote, and checks each player's alerts, sent by
e-mail through SNS. - **The endpoint** invokes it with `{"facts": [...]}` when an answer needs fresher facts.
It reads those, publishes what it wrote and returns the run's report, which the endpoint logs. It also hands
over each fact a player's Claude submits, `{"submit": {...}}`, which is stored once, published and answered
with its receipt (mvp-submissions design C3). - **The owner**
invokes it with `{"probe": true}` (`make probe`, ADR-0010). It reads each approved page once, under ADR-0004's
rules, stores nothing, and reports what each site answered.

Until ADR-0010's result names a site in `FANTADAMUS_READ_FROM_AWS`, the fetcher's allowlist is empty: no page
is requested from AWS (R5.1)."""

from __future__ import annotations

import datetime as dt
import json
import os
import time
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from botocore.exceptions import ClientError

from fantadamus.advice.advisor import load_reading_list
from fantadamus.advice.alerts import Notify, check_player, recent_news
from fantadamus.advice.app import Config, build_app
from fantadamus.advice.calibrate import Calibrator
from fantadamus.advice.submissions import Submitted, store_submitted
from fantadamus.core.clock import Clock, utc_now
from fantadamus.core.clubs import Clubs
from fantadamus.lake.home import Stores
from fantadamus.lake.s3_lake import LAKE_COPY, S3_POOL, LakeCopy
from fantadamus.league.leagues import player_of
from fantadamus.web.cadence import collect_due
from fantadamus.web.collector import Collector, CollectReport, load_collector
from fantadamus.web.fetch import Fetcher, FetchError, Transport, http_transport
from fantadamus.web.readers import UnreadablePageError
from fantadamus.web.sites import ROOT, load_allowed_hosts, sites

SQUADS = "-squads.json"
LISTED = "-listed"
"""After the copy's folder name: this copy only lists bronze, and the folder of the one before, which held it
all, stays as it was left (mvp-cold-start design C3)."""


def sns_notify(sns: Any, topic: str, user: str) -> Notify:
    """An alert for `user`, by e-mail through the topic: the subscription's filter on `user` picks the
    address."""

    def send(title: str, subtitle: str, text: str) -> str | None:
        try:
            sns.publish(
                TopicArn=topic,
                Subject=title[:100],
                Message=f"{subtitle}\n\n{text}",
                MessageAttributes={"user": {"DataType": "String", "StringValue": user}},
            )
        except ClientError as error:
            return f"SNS refused it: {error.response['Error']['Code']}"
        return None

    return send


def probe(collector: Collector, fetcher: Fetcher, clock: Clock) -> list[dict[str, Any]]:
    """Each page the collector reads, read once: what the site answered, and whether the reader knew the
    page."""
    found: list[dict[str, Any]] = []
    for kind, url, read in collector.addresses():
        started = clock()
        entry: dict[str, Any] = {"page": kind, "url": url}
        try:
            page = fetcher.fetch(url)
        except FetchError as error:
            found.append(entry | {"outcome": type(error).__name__, "said": str(error)})
            continue
        try:
            read(page.text)
            recognised = True
        except UnreadablePageError:
            recognised = False
        seconds = (clock() - started).total_seconds()
        bytes_read = len(page.text.encode("utf-8"))
        found.append(
            entry | {"status": page.status, "bytes": bytes_read, "seconds": seconds, "recognised": recognised}
        )
    return found


def _players(stores: Stores) -> list[str]:
    names = (name.removesuffix(SQUADS) for name in stores.squads.files.list("") if name.endswith(SQUADS))
    return sorted({player_of(name) for name in names})  # a league's key is its player's (mvp-leagues C1)


def _scored(calibrator: Calibrator, at: dt.datetime) -> int | None:
    """The round this run scored, if one was due. When scoring fails, the run's log says so and the run goes
    on: the facts it read are still to be published, and the alerts to be checked (mvp-online R5.5)."""
    try:
        report = calibrator.if_due(at)
    except Exception as error:  # whatever it is: the next run tries the scoring again
        print(json.dumps({"scoring failed": f"{type(error).__name__}: {error}"}))
        return None
    return report.round if report is not None else None


def run(
    event: Mapping[str, Any],
    env: Mapping[str, str],
    s3: Any,
    sns: Any,
    *,
    clock: Clock = utc_now,
    transport: Transport = http_transport,
    sleep: Callable[[float], None] = time.sleep,
    monotonic: Callable[[], float] = time.monotonic,
) -> dict[str, Any]:
    bucket, prefix = env["FANTADAMUS_BUCKET"], env.get("FANTADAMUS_PREFIX", "home")
    root = Path(env.get("FANTADAMUS_ROOT", str(ROOT)))
    lake = Path(env.get("FANTADAMUS_LAKE_COPY", str(LAKE_COPY)))
    copy = LakeCopy(s3, bucket, f"{prefix}/lake", lake.with_name(lake.name + LISTED), bronze_listed=True)
    copy.refresh()
    stores = Stores.online(s3, bucket, prefix, copy)
    approved = load_allowed_hosts(root / "config" / "sources.toml")
    clubs = Clubs.from_toml((root / "config" / "clubs.toml").read_text(encoding="utf-8"))
    if "submit" in event:
        submitted = Submitted.model_validate(event["submit"])
        handled = store_submitted(stores.lake, submitted, allowed_hosts=approved, clock=clock, clubs=clubs)
        # Also when it was stored before: a publish that stopped half-way is completed, its marker included.
        copy.publish(clock(), always_mark=handled.receipt is not None)
        rows = handled.receipt.rows if handled.receipt is not None else 0
        print(json.dumps({"submitted": submitted.tool, "rows": rows}))
        return handled.model_dump(mode="json")
    reading = root / "config" / "reading_list.toml"
    config = load_collector(reading)

    def collector(hosts: tuple[str, ...]) -> Collector:
        def fetcher() -> Fetcher:
            return Fetcher(
                allowed_hosts=hosts,
                clock=clock,
                monotonic=monotonic,
                sleep=sleep,
                transport=transport,
                robots_cache=stores.robots,
            )

        return Collector(
            fetcher=fetcher, lake=stores.lake, clubs=clubs, config=config, allowed_hosts=hosts, clock=clock
        )

    if event.get("probe"):  # ADR-0010's one read of each approved page; nothing stored
        reader = collector(approved)
        return {"probe": probe(reader, reader.fetcher(), clock)}
    reads = collector(sites(env, approved))
    if "facts" in event:
        report: CollectReport = reads.collect(event.get("round"), list(event["facts"]) or None)
        copy.publish(clock())
        answered: dict[str, Any] = report.model_dump(mode="json")
        return answered
    due = collect_due(reads, stores.collect_log)
    calibrator = Calibrator(
        lake=stores.lake,
        log=stores.decisions,
        store=stores.calibration,
        clock=clock,
        collector=reads,
        collect_log=stores.collect_log,
    )
    scored = _scored(calibrator, clock())
    published = copy.publish(clock())
    alerts: dict[str, str] = {}
    topic = env.get("FANTADAMUS_ALERTS_TOPIC")
    if topic and sns is not None and recent_news(stores.lake, clock()):
        settings = Config(approved, clubs, load_reading_list(reading), config)
        app = build_app(
            stores, settings, clock, transport=None, collector=None, pages=None, calibrating=False
        )
        for player in _players(stores):
            notify = sns_notify(sns, topic, player)  # the player's address, whichever league (mvp-leagues C7)
            alerts |= check_player(
                app.advisor, stores.leagues, player, stores.alerts, due, notify, recent=True
            )
        print(json.dumps({"alerts": alerts}))  # the run's log: each check's result, a failure's too
    return {
        "due": due.due if due is not None else [],
        "published": published,
        "scored": scored,
        "alerts": alerts,
    }


def handler(event: Mapping[str, Any], context: Any) -> dict[str, Any]:
    """The Lambda's entry point."""
    import boto3

    return run(event, os.environ, boto3.client("s3", config=S3_POOL), boto3.client("sns"))
