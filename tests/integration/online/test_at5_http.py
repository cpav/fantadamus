"""mvp-online AT-5 (R4.1, R4.4; design C4): over HTTP, behind a key, the endpoint serves every tool stdio
serves and gives the same answers, as the player whose key came with the request."""

from __future__ import annotations

import contextlib
import datetime as dt
from collections.abc import AsyncIterator
from pathlib import Path

import httpx2
import pytest
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from fantadamus.advice.app import App
from fantadamus.core.clock import fixed_clock
from fantadamus.lake.duckdb_store import LakeStore
from fantadamus.lake.home import Stores
from fantadamus.mcp.http import http_app, running, user_of
from fantadamus.mcp.keys import Keys, make_key
from fantadamus.mcp.server import AdvisorServer
from fantadamus.mcp.tools import register_tools
from tests.xy_harness import NOW, ask, collect, harness_app, harness_server, harness_stores

pytestmark = pytest.mark.anyio
READ = NOW - dt.timedelta(hours=2)


@contextlib.asynccontextmanager
async def over_http(app: App, keys: Keys, key: str) -> AsyncIterator[Client]:
    """The tools on `app` as the endpoint serves them, called in-process with `key`."""
    server = AdvisorServer(name="fantadamus-test")
    register_tools(server, app, user_of(keys))
    web = http_app(server, keys, public=True)
    async with running(web):
        http = httpx2.AsyncClient(
            transport=httpx2.ASGITransport(app=web),
            base_url="http://endpoint",
            headers={"Authorization": f"Bearer {key}"},
        )
        async with http, Client(streamable_http_client("http://endpoint/mcp", http_client=http)) as client:
            yield client


def _app(root: Path) -> tuple[App, Stores]:
    stores = harness_stores(LakeStore(root))
    return harness_app(stores, fixed_clock(NOW)), stores


async def test_at5_every_tool_and_its_schema_as_on_stdio(tmp_path: Path) -> None:
    app, _ = _app(tmp_path)
    key, digest = make_key()
    keys = Keys(load=lambda: {"user-1": digest}, clock=fixed_clock(NOW))
    async with Client(harness_server(app)) as local, over_http(app, keys, key) as remote:
        here = {tool.name: tool.input_schema for tool in (await local.list_tools()).tools}
        there = {tool.name: tool.input_schema for tool in (await remote.list_tools()).tools}
    assert there == here
    assert len(there) >= 20


async def test_at5_the_same_answer_as_on_stdio(tmp_path: Path) -> None:
    key, digest = make_key()
    keys = Keys(load=lambda: {"user-1": digest}, clock=fixed_clock(NOW))
    local_app, _ = _app(tmp_path / "local")
    remote_app, _ = _app(tmp_path / "remote")
    async with Client(harness_server(local_app)) as local, over_http(remote_app, keys, key) as remote:
        await collect(local, READ)
        await collect(remote, READ)
        assert await ask(remote) == await ask(local)


async def test_at5_each_key_answers_as_its_player(tmp_path: Path) -> None:
    app, stores = _app(tmp_path)
    (_, mine_hash), (theirs, theirs_hash) = make_key(), make_key()
    keys = Keys(load=lambda: {"owner": mine_hash, "friend": theirs_hash}, clock=fixed_clock(NOW))
    async with over_http(app, keys, theirs) as friend:
        await collect(friend, READ)
        result = await friend.call_tool("set_squad", {"players": ["Alfa Nove"]})
    assert not result.is_error, result
    assert stores.squads.get("friend") is not None
    assert stores.squads.get("owner") is None
