"""mvp-online AT-11 (R4.8; design C3): the endpoint copies the lake's `silver/` alone, and every tool it
serves, and a round's score, are as on a whole copy, before and after the real collector publishes."""

from __future__ import annotations

import contextlib
import datetime as dt
import io
import json
import shutil
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from unittest import mock

import boto3
import httpx2
import pytest
from moto import mock_aws

from fantadamus.advice.calibrate import Calibrator
from fantadamus.cli import lambda_collect
from fantadamus.core.clock import fixed_clock
from fantadamus.domains.registry import SUBMITS
from fantadamus.lake.home import Stores
from fantadamus.lake.s3_lake import MARKER, LakeCopy
from fantadamus.mcp import endpoint
from fantadamus.mcp.http import running
from fantadamus.mcp.keys import make_key
from tests.aws_harness import BUCKET, FAKE, REGION
from tests.collect_harness import FakeTime, FakeWeb
from tests.integration.online.test_endpoint import HEADERS, _rpc, _tools, calling
from tests.lineup_harness import AFTER_THE_ROUND, SQUAD, a_round, finished
from tests.xy_harness import NOW, ROOT, SetClock, classic_with

pytestmark = pytest.mark.anyio

LATER = NOW + dt.timedelta(minutes=10)
INJURED = {"clubs": [{"club": "Alfa", "players": [{"name": "Alfa Due", "kind": "muscle"}]}]}
Question = tuple[str, dict[str, Any], str | None]
ASKED: list[tuple[dt.datetime, list[Question]]] = [
    (
        NOW,
        [
            ("best_lineup", {}, "lineup"),
            ("compare_players", {"first": "Beta Nove", "second": "Delta Nove"}, "answer"),
            ("player_outlook", {"player": "Alfa Due"}, "outlook"),
            ("match_card", {"club": "Alfa"}, "card"),
            ("round_overview", {}, "overview"),
            ("leagues", {}, "leagues"),
            ("collect", {"fact": "injuries"}, None),
            ("read_page", {"url": "https://example.org/not-on-the-list"}, None),
            (  # the collector stores and publishes it; each submit tool hands over the same way
                "submit_injuries",
                {
                    "payload": INJURED,
                    "source_url": "https://example.org/injuries",
                    "captured_at": NOW.isoformat(),
                },
                None,
            ),
        ],
    ),
    (  # on the copy as refreshed after that
        LATER,
        [
            ("best_lineup", {}, "lineup"),
            ("compare_players", {"first": "Alfa Due", "second": "Gamma Due"}, "answer"),
            ("player_outlook", {"player": "Alfa Due"}, "outlook"),
            ("match_card", {"club": "Alfa"}, "card"),
            ("round_overview", {}, "overview"),
        ],
    ),
    (
        AFTER_THE_ROUND,
        [
            ("review_round", {"round": 10, "as_advised": True}, "review"),
            ("set_squad", {"players": SQUAD[:20], "same_league": True}, "stored"),
            ("set_league_rules", {"rules": classic_with(lineup=None), "same_league": True}, "stored"),
        ],
    ),
]
"""What each tool is asked, when, and the status of a whole answer, where it has one: not a refresh plan."""


@dataclass
class Watched:
    """The S3 client, noting each object of the lake it's asked for or shown."""

    client: Any
    seen: set[str] = field(default_factory=set)

    def __getattr__(self, name: str) -> Any:
        return getattr(self.client, name)

    def get_object(self, **asked: Any) -> Any:
        self.seen.add(asked["Key"])
        return self.client.get_object(**asked)

    def get_paginator(self, name: str) -> Any:
        outer, real = self, self.client.get_paginator(name)

        class Pages:
            def paginate(self, **asked: Any) -> Iterator[dict[str, Any]]:
                for page in real.paginate(**asked):
                    outer.seen |= {item["Key"] for item in page.get("Contents", [])}
                    yield page

        return Pages()

    def bronze(self) -> set[str]:
        return {key for key in self.seen if "/bronze/" in key}


@dataclass
class TheCollector:
    """The Lambda client's stand-in: each invoke is a run of the real collector, in its own container. No page
    is allowed here, so `collect` stores nothing and a submission is the run that publishes."""

    s3: Any
    env: dict[str, str]
    clock: SetClock

    def invoke(self, **call: Any) -> dict[str, Any]:
        time = FakeTime()
        said = lambda_collect.run(
            json.loads(call["Payload"]),
            self.env | {"FANTADAMUS_LAKE_COPY": self.env["FANTADAMUS_LAKE_COPY"] + "-collector"},
            self.s3,
            None,
            clock=self.clock,
            transport=FakeWeb({}),
            sleep=time.sleep,
            monotonic=time.monotonic,
        )
        return {"StatusCode": 200, "Payload": io.BytesIO(json.dumps(said).encode())}


async def a_finished_round(folder: Path) -> Path:
    """A home with a whole round: every page read, a lineup advised, then the round played and the statistics
    read again. The harness keeps the private files under the lake; here each goes where a home has it."""
    async with a_round(folder / "made", asked=True) as here:
        finished(here)
        assert here.calibrator.collector is not None
        here.collect_log.append(here.calibrator.collector.collect(facts=["player_season"]))
    home = folder / "home"
    for path in (folder / "made" / "lake").iterdir():
        in_lake = path.name in ("bronze", "silver")
        if path.is_dir():
            shutil.copytree(path, home / "lake" / path.name if in_lake else home / path.name)
    shutil.copytree(folder / "made" / "collect", home / "collect", dirs_exist_ok=True)
    return home


def _root(folder: Path) -> Path:
    """The configuration of an installation whose clubs and site are the harness's."""
    config = folder / "root" / "config"
    config.mkdir(parents=True)
    clubs = (f'[clubs.{name}]\nname = "{name.title()}"\n' for name in ("alfa", "beta", "gamma", "delta"))
    (config / "clubs.toml").write_text("".join(clubs), encoding="utf-8")
    (config / "sources.toml").write_text('allowed_hosts = ["example.org"]\n', encoding="utf-8")
    shutil.copy(ROOT / "config" / "reading_list.toml", config)
    (folder / "root" / "docs").mkdir()
    shutil.copy(ROOT / "docs" / "agent-prompt.md", folder / "root" / "docs")
    return folder / "root"


@contextlib.contextmanager
def _as_before() -> Iterator[None]:
    """An endpoint that copies the whole lake, as it did until this task."""

    def whole(client: Any, bucket: str, prefix: str, local: Path, **_silver_only: bool) -> LakeCopy:
        return LakeCopy(client, bucket, prefix, local)

    with mock.patch.object(endpoint, "LakeCopy", whole):
        yield


async def _answers(app: Any, key: str, clock: SetClock) -> dict[str, Any]:
    found: dict[str, Any] = {}
    async with running(app), calling(app, key) as player:
        for now, questions in ASKED:
            clock.now = now
            for tool, arguments, status in questions:
                found[f"{now:%d %H:%M} {tool}"] = result = await _call(player, tool, arguments)
                if status is not None:
                    assert result["structuredContent"]["status"] == status, result
        served = set(await _tools(player))
    asked = {tool for _, questions in ASKED for tool, _, _ in questions}
    assert served - asked == {spec.tool for spec in SUBMITS} - asked  # a new tool has to be asked here too
    return found


async def _call(client: httpx2.AsyncClient, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
    call = _rpc("tools/call", {"name": tool, "arguments": arguments})
    answer = await client.post("/mcp", headers=HEADERS, content=json.dumps(call))
    assert answer.status_code == 200, answer.text
    result: dict[str, Any] = answer.json()["result"]
    return result


async def test_at11_every_answer_is_the_same_on_silver_alone(tmp_path: Path) -> None:
    home, root = await a_finished_round(tmp_path), _root(tmp_path)
    with mock.patch.dict("os.environ", FAKE), mock_aws():
        s3, ssm = boto3.client("s3", region_name=REGION), boto3.client("ssm", region_name=REGION)
        s3.create_bucket(Bucket=BUCKET, CreateBucketConfiguration={"LocationConstraint": REGION})
        key, digest = make_key()
        ssm.put_parameter(Name="/fantadamus/keys/user-1", Value=digest, Type="SecureString")

        async def asked(name: str) -> tuple[dict[str, Any], Any, set[str]]:
            """Each way on a home of its own: the answers, the round's score, and the bronze S3 was asked."""
            for path in (path for path in home.rglob("*") if path.is_file()):
                to = f"{name}/{path.relative_to(home).as_posix()}"
                s3.put_object(Bucket=BUCKET, Key=to, Body=path.read_bytes())
            s3.put_object(Bucket=BUCKET, Key=f"{name}/lake/{MARKER}", Body=b'{"written": 1}')
            env = {
                "FANTADAMUS_BUCKET": BUCKET,
                "FANTADAMUS_PREFIX": name,
                "FANTADAMUS_ROOT": str(root),
                "FANTADAMUS_LAKE_COPY": str(tmp_path / name),
                "FANTADAMUS_READ_FROM_AWS": "example.org",
                "FANTADAMUS_COLLECTOR": "fantadamus-collect",
            }
            watched, clock = Watched(s3), SetClock(NOW)
            app = endpoint.build(env, watched, ssm, clock, TheCollector(s3, env, clock))
            answers = await _answers(app, key, clock)
            lake, silver_only = f"{name}/lake", name == "silver"
            copy = LakeCopy(s3, BUCKET, lake, tmp_path / name, silver_only=silver_only)
            stores = Stores.online(s3, BUCKET, name, copy)
            score = Calibrator(
                stores.lake, stores.decisions, stores.calibration, fixed_clock(AFTER_THE_ROUND)
            ).report(10)
            assert score is not None
            return answers, score, watched.bronze()

        with _as_before():
            whole, whole_score, whole_bronze = await asked("whole")
        silver, silver_score, silver_bronze = await asked("silver")
    assert silver == whole
    assert silver_score == whole_score
    assert whole_bronze  # the lake has bronze, which the whole copy fetched
    assert not silver_bronze
    assert not (tmp_path / "silver" / "bronze").exists()
    before, after = (silver[f"{at:%d %H:%M} player_outlook"] for at in (NOW, LATER))
    assert before != after  # the collector published the injury, and the refreshed copy has it
