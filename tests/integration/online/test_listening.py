"""mvp-online tasks 12 and 15 (R4.7; design C4): a request to listen, which an MCP client may open and keep,
is refused at once, so that it never holds one of the endpoint's places until AWS cuts it off. An older client
asks with a GET, one on the protocol of 2026-07-28 with a POST, `subscriptions/listen`."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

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
MODERN = "2026-07-28"


def modern(method: str, **params: Any) -> tuple[dict[str, str], dict[str, Any]]:
    """A request as a client on the protocol of 2026-07-28 sends it: its headers and its body."""
    about = {
        "io.modelcontextprotocol/protocolVersion": MODERN,
        "io.modelcontextprotocol/clientInfo": {"name": "a-client", "version": "1"},
        "io.modelcontextprotocol/clientCapabilities": {},
    }
    headers = {"Accept": "application/json, text/event-stream", "MCP-Protocol-Version": MODERN}
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params | {"_meta": about}}
    return headers | {"Mcp-Method": method}, body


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


async def test_a_newer_client_asking_to_listen_is_refused_at_once(
    endpoint: tuple[httpx2.AsyncClient, dict[str, str]],
) -> None:
    http, key = endpoint
    headers, body = modern("subscriptions/listen", notifications={"toolsListChanged": True})
    with anyio.fail_after(5):  # before, it stayed open until the function's 60 seconds were up
        refused = await http.post("/mcp", headers=key | headers, json=body)
    assert refused.status_code == 404
    assert refused.json()["error"]["code"] == -32601  # the method isn't served
    headers, body = modern("tools/list")
    listed = await http.post("/mcp", headers=key | headers, json=body)
    assert len(listed.json()["result"]["tools"]) >= 20


async def test_a_newer_client_is_told_there_is_nothing_to_listen_for(
    endpoint: tuple[httpx2.AsyncClient, dict[str, str]],
) -> None:
    http, key = endpoint
    headers, body = modern("server/discover")
    told = (await http.post("/mcp", headers=key | headers, json=body)).json()["result"]["capabilities"]
    assert told["tools"] == {"listChanged": False}
    assert not any((told.get(kind) or {}).get("listChanged") for kind in ("prompts", "resources"))
    assert not (told.get("resources") or {}).get("subscribe")
