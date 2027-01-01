"""mvp-online task 12 (R4.7; design C4): a request to listen, which an MCP client may open and keep, is
refused at once, so that it never holds one of the endpoint's places until AWS cuts it off."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path

import anyio
import httpx2
import pytest

from fantadamus.core.clock import fixed_clock
from fantadamus.lake.duckdb_store import LakeStore
from fantadamus.mcp.http import http_app, running
from fantadamus.mcp.keys import Keys, make_key
from tests.xy_harness import NOW, harness_app, harness_server, harness_stores

pytestmark = pytest.mark.anyio
LISTEN = {"Accept": "text/event-stream"}


@pytest.fixture
async def endpoint(tmp_path: Path) -> AsyncIterator[tuple[httpx2.AsyncClient, dict[str, str]]]:
    """The endpoint's app, called in-process, and the header a player's key goes in."""
    key, digest = make_key()
    server = harness_server(harness_app(harness_stores(LakeStore(tmp_path)), fixed_clock(NOW)))
    web = http_app(server, Keys(load=lambda: {"user-1": digest}, clock=fixed_clock(NOW)), public=True)
    async with (
        running(web),
        httpx2.AsyncClient(transport=httpx2.ASGITransport(app=web), base_url="http://endpoint") as http,
    ):
        yield http, {"Authorization": f"Bearer {key}"}


async def test_a_request_to_listen_is_refused_at_once(
    endpoint: tuple[httpx2.AsyncClient, dict[str, str]],
) -> None:
    http, key = endpoint
    with anyio.fail_after(5):  # before, it stayed open until the function's 60 seconds were up
        refused = await http.get("/mcp", headers=key | LISTEN)
    assert refused.status_code == 405
    assert refused.headers["allow"] == "POST"
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
    both = {"Accept": "application/json, text/event-stream"}
    listed = await http.post("/mcp", headers=key | both, json=body)
    assert listed.status_code == 200
    assert len(listed.json()["result"]["tools"]) >= 20


async def test_without_a_key_it_is_still_the_key_that_is_asked_for(
    endpoint: tuple[httpx2.AsyncClient, dict[str, str]],
) -> None:
    http, _ = endpoint
    assert (await http.get("/mcp", headers=LISTEN)).status_code == 401
