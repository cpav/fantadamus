"""The MCP server over HTTP, behind each player's key (mvp-online R4.1, R4.2; design C4).

The same tools as on stdio, served by the SDK's Streamable HTTP app, stateless and answering in JSON, so that
a function that holds nothing between calls can serve them. In front of it, `key_check` refuses every request
without a known key, with 401, before MCP sees it, and `no_listening` refuses a request to listen, which
would stay open for nothing. The endpoint's `user_of` maps the same header to its player, so each tool answers
as the player whose key came with the request."""

from __future__ import annotations

import contextlib
from collections.abc import AsyncIterator, Awaitable, Callable, MutableMapping
from typing import Any

import anyio
from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings

from fantadamus.mcp.keys import Keys

Scope = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[MutableMapping[str, Any]]]
Send = Callable[[MutableMapping[str, Any]], Awaitable[None]]
ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]
REFUSED = b'{"error": "a key is needed: add it to the connector as Authorization: Bearer <key>"}'

NO_LISTENING = b'{"jsonrpc": "2.0", "id": null, "error": {"code": -32600, "message": "Method Not Allowed"}}'


def _authorization(scope: Scope) -> str | None:
    for name, value in scope.get("headers", []):
        if name.lower() == b"authorization":
            text: str = value.decode("latin-1")
            return text
    return None


def key_check(app: ASGIApp, keys: Keys) -> ASGIApp:
    """`app` behind the players' keys: an HTTP request without a known one gets 401 and goes no further."""

    async def checked(scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and keys.user_for(_authorization(scope)) is None:
            await send(
                {
                    "type": "http.response.start",
                    "status": 401,
                    "headers": [(b"content-type", b"application/json"), (b"www-authenticate", b"Bearer")],
                }
            )
            await send({"type": "http.response.body", "body": REFUSED})
            return
        await app(scope, receive, send)

    return checked


def no_listening(app: ASGIApp) -> ASGIApp:
    """`app`, with a GET answered 405 at once, as MCP lets a server that sends nothing of its own. The SDK
    would keep it open for messages that never come, and on AWS each held one of the endpoint's few places
    until the function's time ran out (mvp-online R4.7). A newer client asks with a POST, which
    `AdvisorServer` doesn't serve."""

    async def answered(scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["method"] == "GET":
            headers = [(b"content-type", b"application/json"), (b"allow", b"POST")]
            await send({"type": "http.response.start", "status": 405, "headers": headers})
            await send({"type": "http.response.body", "body": NO_LISTENING})
            return
        await app(scope, receive, send)

    return answered


def user_of(keys: Keys) -> Callable[[Any], str]:
    """The player a tool's request came from, by the key `key_check` already let through."""

    def user(context: Any) -> str:
        headers = context.headers or {}
        found = keys.user_for(headers.get("authorization"))
        if found is None:  # key_check stops these first; a request that got here without one is refused
            raise PermissionError("no player's key came with this request")
        return found

    return user


def http_app(server: MCPServer, keys: Keys, *, public: bool) -> ASGIApp:
    """The server's tools over Streamable HTTP, behind the keys. On the Mac (`public=False`) the SDK's guard
    against DNS rebinding stays on; behind the function URL the keys are the guard, and the Host is the URL's.
    """
    security = TransportSecuritySettings(enable_dns_rebinding_protection=False) if public else None
    inner: ASGIApp = server.streamable_http_app(
        stateless_http=True, json_response=True, transport_security=security
    )
    return key_check(no_listening(inner), keys)


def serve_http(app: ASGIApp, *, host: str, port: int, log_level: str) -> None:
    """Serve `app` with `uvicorn` until stopped: `serve --http` on the Mac. The SDK's own server, the same as
    the Lambda Web Adapter runs on AWS."""
    import uvicorn  # here, not at the top: only `serve --http` needs it

    uvicorn.run(app, host=host, port=port, log_level=log_level)


@contextlib.asynccontextmanager
async def running(app: ASGIApp) -> AsyncIterator[ASGIApp]:
    """`app` started and, on leaving, stopped, as a server's ASGI lifespan does: for calling it in-process, as
    the answers tool and the tests do. The SDK's stateless app needs its session manager started."""
    to_app, app_reads = anyio.create_memory_object_stream[MutableMapping[str, Any]](2)
    app_writes, from_app = anyio.create_memory_object_stream[MutableMapping[str, Any]](2)

    async def receive() -> MutableMapping[str, Any]:
        return await app_reads.receive()

    async def serve() -> None:
        await app({"type": "lifespan", "asgi": {"version": "3.0"}, "state": {}}, receive, app_writes.send)

    async with anyio.create_task_group() as tasks:
        tasks.start_soon(serve)
        await to_app.send({"type": "lifespan.startup"})
        started = await from_app.receive()
        if started["type"] != "lifespan.startup.complete":
            raise RuntimeError(f"the app didn't start: {started}")
        try:
            yield app
        finally:
            await to_app.send({"type": "lifespan.shutdown"})
            await from_app.receive()
