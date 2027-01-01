"""The collection Lambda on a lake whose records it only lists (mvp-cold-start): S3 watched, made to fail or
damaged on purpose, and the collector as it was before, which copied every record. Players are invented."""

from __future__ import annotations

import contextlib
import datetime as dt
import json
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from unittest import mock

from fantadamus.cli import lambda_collect
from fantadamus.core.clubs import Clubs
from fantadamus.domains.availability.silver import INJURIES
from fantadamus.domains.facts import read_silver
from fantadamus.lake.duckdb_store import LakeStore
from fantadamus.lake.s3_lake import MARKER, LakeCopy
from tests.aws_harness import BUCKET
from tests.memory_s3 import MemoryS3
from tests.submissions_harness import NOON, ONLINE, Collector, client_error, injury, published
from tests.xy_harness import ROOT

LAKE = "home/lake"
BRONZE = f"{LAKE}/bronze/"
ENV = {"FANTADAMUS_BUCKET": BUCKET, "FANTADAMUS_PREFIX": "home"} | ONLINE
MINUTE = dt.timedelta(minutes=1)
CLUBS = Clubs.from_toml((ROOT / "config" / "clubs.toml").read_text(encoding="utf-8"))
"""The real clubs, as the collector maps them."""


def a_lake() -> MemoryS3:
    """S3 with an empty home, in the current layout."""
    marker = b'{"written": 1}'
    return MemoryS3({f"{LAKE}/layout.json": b'{"version": 2}\n', f"{LAKE}/{MARKER}": marker})


@dataclass
class Watched:
    """An S3 client that notes each object asked for, and fails as told for some of them."""

    s3: Any
    fails: Callable[[str], str | None] = lambda _key: None
    """For an object's key, the error a request for it gets, if any."""
    gets: list[str] = field(default_factory=list)
    lists: list[str] = field(default_factory=list)
    writes: list[str] = field(default_factory=list)

    def get_object(self, **asked: Any) -> Any:
        self.gets.append(asked["Key"])
        if code := self.fails(asked["Key"]):
            raise client_error(code, "GetObject")
        return self.s3.get_object(**asked)

    def put_object(self, **asked: Any) -> Any:
        self.writes.append(asked["Key"])
        return self.s3.put_object(**asked)

    def delete_object(self, **asked: Any) -> Any:
        self.writes.append(asked["Key"])
        return self.s3.delete_object(**asked)

    def get_paginator(self, name: str) -> Any:
        pages = self.s3.get_paginator(name)

        def paginate(**asked: Any) -> Any:
            self.lists.append(asked["Prefix"])
            return pages.paginate(**asked)

        return mock.Mock(paginate=paginate)

    def __getattr__(self, name: str) -> Any:
        return getattr(self.s3, name)

    def records(self) -> list[str]:
        """The bronze records asked for."""
        return [key for key in self.gets if key.startswith(BRONZE)]


def submission(name: str, minute: int = 0) -> dict[str, Any]:
    """The event of an injury a player's Claude read `minute` minutes after noon."""
    given = injury(name, NOON + minute * MINUTE) | {"published_at": None}
    return {"submit": {"tool": "submit_injuries", "submitted_by": "friend", **given}}


def on_s3(s3: Any, under: str = f"{LAKE}/") -> dict[str, str]:
    """Each object of the lake, with its ETag."""
    pages = s3.get_paginator("list_objects_v2").paginate(Bucket=BUCKET, Prefix=under)
    return {item["Key"]: item["ETag"] for page in pages for item in page.get("Contents", [])}


def injured(s3: Any, folder: Path) -> list[str]:
    """The injured players in the lake on S3, in the order they're stored."""
    return [row.name for row in read_silver(LakeStore(published(s3, folder)), INJURIES)]


def out_of_step(s3: Any) -> None:
    """The injuries' table as a store that stopped half-way leaves it, published: the next store has to write
    it again from every record."""
    s3.put_object(Bucket=BUCKET, Key=f"{LAKE}/silver/{INJURIES.table.name}/_storing", Body=b"")
    moved(s3)


def moved(s3: Any) -> None:
    """The marker moved, as another run's publish moves it."""
    written = json.loads(s3.get_object(Bucket=BUCKET, Key=f"{LAKE}/{MARKER}")["Body"].read())["written"]
    s3.put_object(Bucket=BUCKET, Key=f"{LAKE}/{MARKER}", Body=json.dumps({"written": written + 1}).encode())


@contextlib.contextmanager
def as_before() -> Iterator[None]:
    """The collector that copied the whole lake, records included, into the folder it's given."""

    def whole(client: Any, bucket: str, prefix: str, local: Path, **_listed: bool) -> LakeCopy:
        return LakeCopy(client, bucket, prefix, local.with_name(local.name.removesuffix("-listed")))

    with mock.patch.object(lambda_collect, "LakeCopy", whole):
        yield


def a_collector(s3: Any, folder: Path) -> Collector:
    return Collector(s3, dict(ENV), folder)


def a_few(s3: Any, folder: Path, names: tuple[str, ...] = ("Rossi", "Neri", "Verdi")) -> Collector:
    """A collector that has stored an injury for each name, a minute apart."""
    collector = a_collector(s3, folder)
    for minute, name in enumerate(names):
        collector.now = NOON + minute * MINUTE
        collector.run(submission(name, minute))
    collector.now += MINUTE
    return collector
