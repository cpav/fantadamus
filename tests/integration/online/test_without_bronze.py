"""What `mvp-cold-start` rests on: the endpoint never reads the lake's `bronze/`. On a copy without it, every
tool the endpoint serves answers as it does on a whole copy, before and after the copy is refreshed."""

from __future__ import annotations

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

from fantadamus.domains.registry import SUBMITS
from fantadamus.lake.s3_lake import MARKER
from fantadamus.mcp import endpoint
from fantadamus.mcp.http import running
from fantadamus.mcp.keys import make_key
from fantadamus.web.collector import CollectReport
from tests.aws_harness import BUCKET, FAKE, REGION
from tests.integration.online.test_endpoint import HEADERS, _rpc, _tools, calling
from tests.lineup_harness import AFTER_THE_ROUND, SQUAD, a_round, finished
from tests.xy_harness import NOW, ROOT, SetClock, classic_with

pytestmark = pytest.mark.anyio

LAKE = ("bronze", "silver")
BEFORE: list[tuple[str, dict[str, Any], str]] = [
    ("best_lineup", {}, "lineup"),
    ("compare_players", {"first": "Beta Nove", "second": "Delta Nove"}, "answer"),
    ("player_outlook", {"player": "Alfa Uno"}, "outlook"),
    ("match_card", {"club": "Alfa"}, "card"),
    ("round_overview", {}, "overview"),
]
"""Asked before the round, each with the status of a whole answer: no refresh plan, no missing fact."""
AFTER: list[tuple[str, dict[str, Any], str]] = [
    ("review_round", {"round": 10, "as_advised": True}, "review"),
    ("set_squad", {"players": SQUAD[:20], "same_league": True}, "stored"),
]
OTHERS: list[tuple[str, dict[str, Any]]] = [
    ("leagues", {}),
    ("collect", {"fact": "injuries"}),
    ("read_page", {"url": "https://example.org/not-on-the-list"}),
    ("set_league_rules", {"rules": classic_with(lineup=None), "same_league": True}),
    (
        "submit_injuries",  # each submit tool hands over the same way
        {
            "payload": {"clubs": [{"club": "Alfa", "players": [{"name": "Alfa Due", "kind": "muscle"}]}]},
            "source_url": "https://example.org/injuries",
            "captured_at": NOW.isoformat(),
        },
    ),
]


@dataclass
class NoBronze:
    """S3 to an endpoint whose copy leaves bronze out: no listing shows it, and asking for it fails."""

    client: Any
    hidden: set[str] = field(default_factory=set)

    def __getattr__(self, name: str) -> Any:
        return getattr(self.client, name)

    def get_object(self, **asked: Any) -> Any:
        assert "/bronze/" not in asked["Key"]
        return self.client.get_object(**asked)

    def get_paginator(self, name: str) -> Any:
        outer, real = self, self.client.get_paginator(name)

        class Pages:
            def paginate(self, **asked: Any) -> Iterator[dict[str, Any]]:
                for page in real.paginate(**asked):
                    found = page.get("Contents", [])
                    outer.hidden |= {item["Key"] for item in found if "/bronze/" in item["Key"]}
                    yield {"Contents": [item for item in found if "/bronze/" not in item["Key"]]}

        return Pages()


@dataclass
class Collecting:
    """The collection Lambda's stand-in: a run adds a bronze record and moves the marker, so that the endpoint
    refreshes its copy; a submission gets a receipt."""

    s3: Any
    prefix: str
    runs: int = 0

    def invoke(self, **call: Any) -> dict[str, Any]:
        self.runs += 1
        added = f"{self.prefix}/lake/bronze/injuries/run-{self.runs}.parquet"
        self.s3.put_object(Bucket=BUCKET, Key=added, Body=b"new")
        marker = json.dumps({"written": 1 + self.runs}).encode()
        self.s3.put_object(Bucket=BUCKET, Key=f"{self.prefix}/lake/{MARKER}", Body=marker)
        if "submit" in json.loads(call["Payload"]):
            said = json.dumps({"receipt": {"bronze_id": f"run-{self.runs}", "rows": 1}})
        else:
            said = CollectReport(started_at=NOW, finished_at=NOW, round=None, pages=[]).model_dump_json()
        return {"StatusCode": 200, "Payload": io.BytesIO(said.encode())}


async def _a_finished_round(folder: Path) -> Path:
    """A whole round on disk: every page read, a lineup advised, then the round played and the statistics
    read again. The harness keeps the private files under the lake; here each goes where a home has it."""
    async with a_round(folder / "made", asked=True) as here:
        finished(here)
        assert here.calibrator.collector is not None
        here.calibrator.collector.collect(facts=["player_season"])
    home = folder / "home"
    for path in (folder / "made" / "lake").iterdir():
        target = home / "lake" / path.name if path.name in LAKE else home / path.name
        if path.is_dir():
            shutil.copytree(path, target)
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


async def _call(client: httpx2.AsyncClient, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
    call = _rpc("tools/call", {"name": tool, "arguments": arguments})
    answer = await client.post("/mcp", headers=HEADERS, content=json.dumps(call))
    assert answer.status_code == 200, answer.text
    result: dict[str, Any] = answer.json()["result"]
    return result


async def _asked(s3: Any, ssm: Any, key: str, env: dict[str, str], lambdas: Any) -> dict[str, Any]:
    """What a new container of the endpoint answers to every tool, in turn."""
    clock, found = SetClock(NOW), {}
    async with running(endpoint.build(env, s3, ssm, clock, lambdas)) as app, calling(app, key) as player:
        served = set(await _tools(player))
        for now, questions in ((NOW, BEFORE), (AFTER_THE_ROUND, AFTER)):
            clock.now = now
            for tool, arguments, status in questions:
                found[tool] = await _call(player, tool, arguments)
                assert found[tool].get("structuredContent", {}).get("status") == status, found[tool]
        for tool, arguments in OTHERS:
            found[tool] = await _call(player, tool, arguments)
        found["best_lineup, refreshed"] = await _call(player, "best_lineup", {"as_of": NOW.isoformat()})
    not_asked = {spec.tool for spec in SUBMITS} - {"submit_injuries"}
    assert served - set(found) == not_asked  # so a new tool is asked too
    return found


async def test_every_tool_answers_the_same_without_bronze(tmp_path: Path) -> None:
    home, root = await _a_finished_round(tmp_path), _root(tmp_path)
    with mock.patch.dict("os.environ", FAKE), mock_aws():
        s3, ssm = boto3.client("s3", region_name=REGION), boto3.client("ssm", region_name=REGION)
        s3.create_bucket(Bucket=BUCKET, CreateBucketConfiguration={"LocationConstraint": REGION})
        key, digest = make_key()
        ssm.put_parameter(Name="/fantadamus/keys/user-1", Value=digest, Type="SecureString")

        async def asked(name: str, client: Any) -> tuple[dict[str, Any], Collecting]:
            for path in (path for path in home.rglob("*") if path.is_file()):
                s3.put_object(
                    Bucket=BUCKET, Key=f"{name}/{path.relative_to(home).as_posix()}", Body=path.read_bytes()
                )
            s3.put_object(Bucket=BUCKET, Key=f"{name}/lake/{MARKER}", Body=b'{"written": 1}')
            env = {
                "FANTADAMUS_BUCKET": BUCKET,
                "FANTADAMUS_PREFIX": name,
                "FANTADAMUS_ROOT": str(root),
                "FANTADAMUS_LAKE_COPY": str(tmp_path / name),
                "FANTADAMUS_READ_FROM_AWS": "example.org",
                "FANTADAMUS_COLLECTOR": "fantadamus-collect",
            }
            lambdas = Collecting(s3, name)
            return await _asked(client, ssm, key, env, lambdas), lambdas

        whole, _ = await asked("whole", s3)
        without = NoBronze(s3)
        silver_only, collecting = await asked("silver", without)
    assert silver_only == whole
    assert (tmp_path / "whole" / "bronze").is_dir()
    assert not (tmp_path / "silver" / "bronze").exists()
    assert len(without.hidden) > collecting.runs > 1  # the home had bronze, and the copy was refreshed
