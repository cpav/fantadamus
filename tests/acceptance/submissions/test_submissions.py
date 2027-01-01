"""mvp-submissions AT-1 to AT-4 and AT-6: a fact a player's Claude submits online is stored by the collector,
kept and shared, and never said to be stored when it isn't. On `moto`, over HTTP, with the real endpoint and
the real collector."""

from __future__ import annotations

import contextlib
import datetime as dt
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import anyio
import httpx2
import pytest

from fantadamus.lake.s3_lake import LakeCopy
from fantadamus.mcp import endpoint
from fantadamus.mcp.http import running
from tests.integration.online.test_endpoint import _tools, aws_with_a_home, calling
from tests.submissions_harness import (
    NOON,
    ONLINE,
    PAGE,
    Collector,
    client_error,
    injury,
    names,
    published,
    records,
    silver,
    submitted,
    tree,
)

pytestmark = pytest.mark.anyio


@dataclass
class Online:
    s3: Any
    collector: Collector
    here: httpx2.AsyncClient
    """A player's Claude, answered by one container."""
    there: httpx2.AsyncClient
    """A request answered by another."""
    one: Path
    other: Path


@contextlib.asynccontextmanager
async def online(tmp_path: Path, now: dt.datetime = NOON) -> AsyncIterator[Online]:
    with aws_with_a_home(tmp_path) as (s3, ssm, key, env):
        env |= ONLINE
        collector = Collector(s3, env, tmp_path, now=now)
        one, other = tmp_path / "one", tmp_path / "other"

        def container(lake: Path) -> Any:
            mine = env | {"FANTADAMUS_LAKE_COPY": str(lake)}
            return endpoint.build(mine, s3, ssm, clock=lambda: collector.now, lambdas=collector)

        first, second = container(one), container(other)
        async with (
            running(first),
            running(second),
            calling(first, key) as here,
            calling(second, key) as there,
        ):
            yield Online(s3, collector, here, there, one, other)


async def test_at1_a_submission_is_kept_and_shared(tmp_path: Path) -> None:
    async with online(tmp_path) as now:
        read = NOON - dt.timedelta(minutes=2)
        assert (await submitted(now.here, injury(at=read)))[0]
        [record] = records(published(now.s3, tmp_path / "s3"))
        assert record.submitted_by == "owner"  # the player whose key it was, not the collector
        assert (record.source_url, record.captured_at, record.received_at) == (PAGE, read, NOON)
        for client, lake in ((now.there, now.other), (now.here, now.one)):
            await _tools(client)  # any later request, in any container
            assert names(lake) == ["Rossi"]


@pytest.mark.parametrize("fact", ["injuries", "suspensions"])
async def test_at2_a_submission_outlives_the_next_run(tmp_path: Path, fact: str) -> None:
    async with online(tmp_path) as now:
        assert (await submitted(now.here, injury()))[0]
        now.collector.now += dt.timedelta(minutes=10)
        now.collector.run({"facts": [fact]})
        await _tools(now.here)
        assert "Rossi" in names(now.one)
        assert tree(now.one) == silver(published(now.s3, tmp_path / "s3"))


async def test_at2_the_copy_is_the_lake_across_the_end_of_a_month(tmp_path: Path) -> None:
    """Before, a submission replaced its month's file in the container's copy, and the next month's run left
    that month's published rows out of every answer there."""
    async with online(tmp_path, dt.datetime(2026, 12, 30, 12, tzinfo=dt.UTC)) as now:
        now.collector.run({"facts": ["injuries"]})
        now.collector.now = dt.datetime(2026, 12, 31, 23, 30, tzinfo=dt.UTC)
        assert (await submitted(now.here, injury(at=now.collector.now)))[0]
        now.collector.now += dt.timedelta(hours=1)
        now.collector.injured = "Neri"
        now.collector.run({"facts": ["injuries"]})
        await _tools(now.here)
        assert names(now.one) == ["Bianchi", "Neri", "Rossi"]
        assert tree(now.one) == silver(published(now.s3, tmp_path / "s3"))


@pytest.mark.parametrize(
    ("wrong", "reason"),
    [
        ({"url": "https://example.com/injured"}, "source_url host example.com is not on the allowlist"),
        ({"club": "Atlantide"}, "unknown club 'Atlantide'"),
    ],
)
async def test_at3_a_broken_rule_is_refused_with_its_reason(
    tmp_path: Path, wrong: dict[str, Any], reason: str
) -> None:
    async with online(tmp_path) as now:
        stored, said = await submitted(now.here, injury(**wrong))
        assert not stored
        assert reason in said
        assert records(published(now.s3, tmp_path / "s3")) == []


async def test_at4_a_busy_collector_is_waited_for(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(endpoint, "PAUSE", 0.01)
    async with online(tmp_path) as now:
        now.collector.busy_for = 3
        assert (await submitted(now.here, injury()))[0]
        assert names(published(now.s3, tmp_path / "s3")) == ["Rossi"]


async def test_at4_busy_for_too_long_says_it_wasnt_stored(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(endpoint, "PAUSE", 0.01)
    monkeypatch.setattr(endpoint, "BUSY_WAIT", 0.05)
    async with online(tmp_path) as now:
        now.collector.busy_for = 1000
        stored, said = await submitted(now.here, injury())
        assert not stored
        assert "didn't store this" in said
        assert "Submit it again in a minute" in said
        now.collector.busy_for = 0
        assert (await submitted(now.here, injury()))[0]
        assert len(records(published(now.s3, tmp_path / "s3"))) == 1


async def test_at4_a_slow_start_leaves_its_first_request_less_time(tmp_path: Path) -> None:
    """A container whose start took most of the minute answers in it: its first submission doesn't wait for a
    busy collector, and its next one does."""
    with aws_with_a_home(tmp_path) as (s3, ssm, key, env):
        env |= ONLINE
        collector = Collector(s3, env, tmp_path)
        slow = endpoint.build(
            env | {"FANTADAMUS_LAKE_COPY": str(tmp_path / "slow")},
            s3,
            ssm,
            clock=lambda: NOON,
            lambdas=collector,
            started=time.monotonic() - endpoint.ANSWERED_BY + endpoint.STORING,
        )
        async with running(slow), calling(slow, key) as client:
            await client.get(
                "/"
            )  # the web adapter asks whether the app is ready before it passes a request on
            collector.busy_for = 1
            stored, said = await submitted(client, injury())
            assert (stored, collector.busy_for) == (False, 0)
            assert "didn't store this" in said
            collector.busy_for = 1
            assert (await submitted(client, injury()))[0]


async def test_at4_a_failed_publish_is_never_said_to_be_stored(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async with online(tmp_path) as now:
        with monkeypatch.context() as broken:

            def fails(*_: Any, **__: Any) -> int:
                raise client_error("SlowDown", "PutObject")

            broken.setattr(LakeCopy, "publish", fails)
            stored, said = await submitted(now.here, injury())
        assert not stored
        assert "couldn't confirm" in said
        now.collector.now += dt.timedelta(minutes=1)
        for _ in range(2):  # submitted again, and again after a receipt that got lost
            assert (await submitted(now.here, injury()))[0]
        lake = published(now.s3, tmp_path / "s3")
        assert len(records(lake)) == 1
        assert names(lake) == ["Rossi"]


async def test_at4_several_at_once_are_each_stored(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(endpoint, "PAUSE", 0.01)
    async with online(tmp_path) as now:
        found: list[bool] = []

        async def one(client: httpx2.AsyncClient, name: str) -> None:
            found.append((await submitted(client, injury(name)))[0])

        async with anyio.create_task_group() as tasks:
            tasks.start_soon(one, now.here, "Rossi")
            tasks.start_soon(one, now.there, "Neri")
        assert found == [True, True]
        assert names(published(now.s3, tmp_path / "s3")) == ["Neri", "Rossi"]


@pytest.mark.parametrize("missing", ["FANTADAMUS_COLLECTOR", "FANTADAMUS_READ_FROM_AWS"])
async def test_at6_without_a_collector_it_refuses(tmp_path: Path, missing: str) -> None:
    with aws_with_a_home(tmp_path) as (s3, ssm, key, env):
        env |= {**ONLINE, missing: ""}
        app = endpoint.build(env, s3, ssm, clock=lambda: NOON, lambdas=Collector(s3, env, tmp_path))
        async with running(app), calling(app, key) as here:
            stored, said = await submitted(here, injury())
        assert not stored
        assert "can't store" in said
        assert names(tmp_path / "lake") == []
