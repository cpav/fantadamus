"""The MCP tools: each its description, its input and a call to the application (mvp-app design C3, C4).

`register_tools` is the one wiring of the tools onto an application, for `serve` and for every test harness.
`user_of` says, from a request's context, who is asking: the local server's user, or, online, the signed-in
one."""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from fantadamus.advice.app import App, UserOf
from fantadamus.mcp.tools import (
    cards,
    collect,
    compare,
    league,
    leagues,
    lineup,
    outlook,
    pages,
    review,
    squad,
    submit,
)


def register_tools(server: MCPServer, app: App, user_of: UserOf) -> None:
    """Every tool, on `app`. `collect` and `read_page` only when the application reads the web and logs it."""
    submit.register(server, app, user_of)
    league.register(server, app, user_of)
    leagues.register(server, app, user_of)
    if app.collector is not None and app.collect_log is not None:
        collect.register(server, app)
    if app.pages is not None:
        pages.register(server, app)
    compare.register(server, app, user_of)
    outlook.register(server, app, user_of)
    squad.register(server, app, user_of)
    lineup.register(server, app, user_of)
    cards.register(server, app, user_of)
    review.register(server, app, user_of)
