"""The submit tools: Claude reads an approved page and submits what it says (ADR-0005; design C2, C3).

Each tool takes the page's facts as its contract, so Claude sees the schema, plus where and when the page was
read. A rejected submission (a contract or quality rule, a host off the allowlist, an unknown club) is an
error whose text says why, and nothing is stored. Online, the collector stores it (mvp-submissions).
"""

from __future__ import annotations

from collections.abc import Callable

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import AwareDatetime

from fantadamus.advice.app import App, UserOf
from fantadamus.advice.submissions import Submitted
from fantadamus.contracts.base import Contract
from fantadamus.domains import facts
from fantadamus.domains.facts import Receipt
from fantadamus.domains.registry import SUBMITS, SubmitSpec


def register(server: MCPServer, app: App, user_of: UserOf) -> None:
    """Add the submit tools, one for each entry in the registry's `SUBMITS`, storing into the application's
    lake, or handing over to the process that does, as the user who submits."""
    store, hosts, clock, clubs = app.stores.lake, app.config.allowed_hosts, app.clock, app.config.clubs

    def submit(
        submitted_by: str,
        spec: SubmitSpec,
        payload: Contract,
        source_url: str,
        captured_at: AwareDatetime,
        published_at: AwareDatetime | None,
    ) -> Receipt:
        try:
            if app.hand_over is not None:
                return app.hand_over(
                    Submitted(
                        tool=spec.tool,
                        payload=payload.model_dump(mode="json"),
                        source_url=source_url,
                        captured_at=captured_at,
                        published_at=published_at,
                        submitted_by=submitted_by,
                    )
                )
            return facts.submit(
                store,
                spec.domain,
                payload,
                source_url=source_url,
                captured_at=captured_at,
                published_at=published_at,
                allowed_hosts=hosts,
                clock=clock,
                submitted_by=submitted_by,
                clubs=clubs,
            )
        except ValueError as rejection:  # the reason reaches Claude; other errors stay on the server
            raise ToolError(str(rejection)) from rejection

    def made(spec: SubmitSpec) -> Callable[..., Receipt]:
        """One submit tool, its payload the domain's contract (mvp-app R5.1)."""

        def tool(
            ctx: Context,
            payload: Contract,
            source_url: str,
            captured_at: AwareDatetime,
            published_at: AwareDatetime | None = None,
        ) -> Receipt:
            return submit(user_of(ctx), spec, payload, source_url, captured_at, published_at)

        tool.__name__ = tool.__qualname__ = spec.tool
        tool.__annotations__ = {**tool.__annotations__, "payload": spec.domain.contract}
        return tool

    for spec in SUBMITS:
        server.tool(name=spec.tool, description=spec.description)(made(spec))
