"""mvp-online R4.1, R4.2, R5.1 (design C4, C5): the endpoint as the Lambda builds it from its environment,
on `moto`: the keys from SSM, the home on S3, the lake's copy refreshed when the collector has written, and no
page read from AWS: neither `collect` nor `read_page` is served until ADR-0010 allows it."""

from __future__ import annotations

import contextlib
import json
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from typing import Any
from unittest import mock

import boto3
import httpx2
import pytest
from moto import mock_aws

from fantadamus.lake.s3_lake import MARKER
from fantadamus.mcp import endpoint
from fantadamus.mcp.http import running
from fantadamus.mcp.keys import make_key
from tests.aws_harness import BUCKET, FAKE, REGION

pytestmark = pytest.mark.anyio


@contextlib.contextmanager
def aws_with_a_home(tmp_path: Path) -> Iterator[tuple[Any, Any, str, dict[str, str]]]:
    with mock.patch.dict("os.environ", FAKE), mock_aws():
        s3, ssm = boto3.client("s3", region_name=REGION), boto3.client("ssm", region_name=REGION)
        s3.create_bucket(Bucket=BUCKET, CreateBucketConfiguration={"LocationConstraint": REGION})
        s3.put_object(Bucket=BUCKET, Key="home/lake/layout.json", Body=b'{"version": 2}\n')
        s3.put_object(Bucket=BUCKET, Key=f"home/lake/{MARKER}", Body=b'{"written": 1}')
        key, digest = make_key()
        ssm.put_parameter(Name="/fantadamus/keys/owner", Value=digest, Type="SecureString")
        env = {"FANTADAMUS_BUCKET": BUCKET, "FANTADAMUS_LAKE_COPY": str(tmp_path / "lake")}
        yield s3, ssm, key, env


@contextlib.asynccontextmanager
async def calling(app: Any, key: str | None) -> AsyncIterator[httpx2.AsyncClient]:
    """A caller of the started `app`, with `key` or none."""
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    transport = httpx2.ASGITransport(app=app)
    async with httpx2.AsyncClient(transport=transport, base_url="http://endpoint", headers=headers) as client:
        yield client


def _rpc(method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}


HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}


async def _tools(client: httpx2.AsyncClient) -> list[str]:
    answer = await client.post("/mcp", headers=HEADERS, content=json.dumps(_rpc("tools/list")))
    assert answer.status_code == 200, answer.text
    return sorted(tool["name"] for tool in answer.json()["result"]["tools"])


async def test_the_endpoint_serves_the_tools_behind_the_keys_in_ssm(tmp_path: Path) -> None:
    with aws_with_a_home(tmp_path) as (s3, ssm, key, env):
        app = endpoint.build(env, s3, ssm)
        async with running(app), calling(app, None) as anyone, calling(app, key) as owner:
            assert (await anyone.post("/mcp", headers=HEADERS, content=b"{}")).status_code == 401
            names = await _tools(owner)
        assert "best_lineup" in names
        assert "compare_players" in names
        assert "collect" not in names  # no page is read from AWS before ADR-0010's result (R5.1)
        assert "read_page" not in names


async def test_each_request_sees_what_the_collector_last_published(tmp_path: Path) -> None:
    with aws_with_a_home(tmp_path) as (s3, ssm, key, env):
        app = endpoint.build(env, s3, ssm)
        copy = tmp_path / "lake"
        assert (copy / "layout.json").is_file()
        s3.put_object(Bucket=BUCKET, Key="home/lake/bronze/fixtures/new.parquet", Body=b"new rows")
        s3.put_object(Bucket=BUCKET, Key=f"home/lake/{MARKER}", Body=b'{"written": 2}')
        async with running(app), calling(app, key) as owner:
            await _tools(owner)
        assert (copy / "bronze" / "fixtures" / "new.parquet").read_bytes() == b"new rows"
