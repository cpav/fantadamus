"""`read_page`: Fantadamus fetches a page on the reading list and hands Claude its text, and Claude submits
the facts it finds (mvp-collect design C3.2; R3.2, R3.3).

Only an address that a listed page or pattern matches is fetched, with a placeholder such as `{club}` matching
one path segment; anything else is refused before any request. Fetching follows the polite fetcher's rules
(C1), and nothing is stored here: the text exists only in the tool result (R2.4).
"""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from fantadamus.advice.app import App
from fantadamus.advice.pages import (
    NoSuchPartError,
    NotOnReadingListError,
    PageRead,
)
from fantadamus.web.fetch import FetchError


def register(server: MCPServer, app: App) -> None:
    """Add `read_page` to `server`, when the application reads the web."""
    reader = app.pages
    if reader is None:
        raise ValueError("read_page needs an application that reads the web")

    @server.tool(
        description="Fetch a page on the reading list and return its text, with the facts it carries and "
        "the submit tool for each. Read the facts from the text, then submit each with `url` as source_url "
        "and `fetched_at` as captured_at. A long page comes in parts: read the next with `part`. Only listed "
        "pages and the links shown with their address can be read; a page that can't be fetched says why, so "
        "move to the next listed page."
    )
    def read_page(url: str, part: int = 1) -> PageRead:
        try:
            return reader.read(url, part)
        except (NotOnReadingListError, NoSuchPartError, FetchError) as error:
            raise ToolError(str(error)) from error
