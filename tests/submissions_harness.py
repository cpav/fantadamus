"""Two endpoints, as two containers, and the collection Lambda between them, on one home on `moto`
(mvp-submissions). The Lambda client is a stand-in that runs the real collector, one run at a time as its
reserved concurrency allows, each new container on a folder of its own. Players and injuries are invented."""

from __future__ import annotations

import datetime as dt
import io
import json
import threading
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx2
from botocore.exceptions import ClientError

from fantadamus.cli import lambda_collect
from fantadamus.contracts.envelope import BronzeEnvelope
from fantadamus.domains.availability.silver import INJURIES
from fantadamus.domains.facts import read_silver
from fantadamus.lake.duckdb_store import LakeStore
from fantadamus.lake.s3_lake import LakeCopy
from fantadamus.web.fetch import Response
from tests.aws_harness import BUCKET
from tests.collect_harness import HTML, FakeTime, FakeWeb
from tests.integration.online.test_collector import ROBOTS
from tests.integration.online.test_endpoint import HEADERS, _rpc
from tests.sources_pages import injured_page, suspended_page

NOON = dt.datetime(2026, 12, 14, 12, tzinfo=dt.UTC)
PAGE = "https://www.fantacalcio.it/infortunati-serie-a"
BANS = "https://www.fantacalcio.it/squalificati-e-diffidati-campionato-serie-a"
ONLINE = {"FANTADAMUS_READ_FROM_AWS": "fantacalcio.it", "FANTADAMUS_COLLECTOR": "fantadamus-collect"}


def client_error(code: str, call: str = "Invoke") -> ClientError:
    return ClientError({"Error": {"Code": code, "Message": code}}, call)


@dataclass
class Collector:
    """The collection Lambda, as the endpoint's Lambda client reaches it."""

    s3: Any
    env: dict[str, str]
    folder: Path
    now: dt.datetime = NOON
    busy_for: int = 0
    """How many more invokes find it in the middle of a run."""
    container: int = 0
    asked: list[dict[str, Any]] = field(default_factory=list)
    injured: str = "Bianchi"
    _one: threading.Lock = field(default_factory=threading.Lock)

    @property
    def lake(self) -> Path:
        """Where the container now running keeps its copy (mvp-cold-start design C3)."""
        return self.folder / f"collector-{self.container}-listed"

    def invoke(self, **call: Any) -> dict[str, Any]:
        assert call["FunctionName"] == "fantadamus-collect"
        assert call["InvocationType"] == "RequestResponse"  # waited for
        if self.busy_for > 0:
            self.busy_for -= 1
            raise client_error("TooManyRequestsException")
        if not self._one.acquire(blocking=False):
            raise client_error("TooManyRequestsException")
        try:
            event = json.loads(call["Payload"])
            self.asked.append(event)
            return {"StatusCode": 200, "Payload": io.BytesIO(json.dumps(self.run(event)).encode())}
        except ClientError as error:  # the function failed: AWS answers 200 and names the error
            failed = json.dumps({"errorMessage": str(error)}).encode()
            return {"StatusCode": 200, "FunctionError": "Unhandled", "Payload": io.BytesIO(failed)}
        finally:
            self._one.release()

    def run(self, event: Mapping[str, Any], topic: Any = None) -> dict[str, Any]:
        time = FakeTime()
        injured = injured_page({"Inter": [(self.injured, "Lesione al flessore.")]})
        pages = {
            **ROBOTS,
            PAGE: Response(200, HTML, injured.encode()),
            BANS: Response(200, HTML, suspended_page({"Inter": ([], ["Verdi"])}).encode()),
        }
        return lambda_collect.run(
            event,
            self.env | {"FANTADAMUS_LAKE_COPY": str(self.folder / f"collector-{self.container}")},
            self.s3,
            topic,
            clock=lambda: self.now,
            transport=FakeWeb(pages),
            sleep=time.sleep,
            monotonic=time.monotonic,
        )


def injury(
    name: str = "Rossi", at: dt.datetime = NOON, *, club: str = "Inter", url: str = PAGE
) -> dict[str, Any]:
    """What Claude gives `submit_injuries`: one injured player."""
    return {
        "payload": {"clubs": [{"club": club, "players": [{"name": name, "kind": "muscle"}]}]},
        "source_url": url,
        "captured_at": at.isoformat(),
    }


async def submitted(client: httpx2.AsyncClient, arguments: dict[str, Any]) -> tuple[bool, str]:
    """A call of `submit_injuries` over HTTP: whether it was stored, and what Claude reads."""
    call = _rpc("tools/call", {"name": "submit_injuries", "arguments": arguments})
    answer = await client.post("/mcp", headers=HEADERS, content=json.dumps(call))
    assert answer.status_code == 200, answer.text
    result = answer.json()["result"]
    return not result.get("isError", False), result["content"][0]["text"]


def names(lake: Path) -> list[str]:
    """The injured players a copy of the lake holds."""
    return sorted(row.name for row in read_silver(LakeStore(lake), INJURIES))


def published(s3: Any, folder: Path) -> Path:
    """The lake on S3, as a new container would copy it."""
    LakeCopy(s3, BUCKET, "home/lake", folder).refresh()
    return folder


def records(lake: Path) -> list[BronzeEnvelope]:
    return [record.envelope for record in LakeStore(lake).read_bronze(INJURIES.source)]


def tree(lake: Path) -> dict[str, bytes]:
    """A copy's files, as readers see them."""
    found = (path for path in lake.rglob("*") if path.is_file() and not path.name.startswith("."))
    return {path.relative_to(lake).as_posix(): path.read_bytes() for path in found}


def silver(lake: Path) -> dict[str, bytes]:
    """A copy's silver files: all an endpoint's copy of that lake holds (mvp-online R4.8)."""
    return {name: data for name, data in tree(lake).items() if name.startswith("silver/")}
