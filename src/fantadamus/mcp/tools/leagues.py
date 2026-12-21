"""`leagues`: the user's leagues, named, renamed, set aside and brought back (mvp-leagues design C4; R1.3,
R1.4)."""

from __future__ import annotations

from mcp.server.mcpserver import Context, MCPServer

from fantadamus.advice.app import App, UserOf
from fantadamus.advice.leagues import LeaguesResult, change_leagues


def register(server: MCPServer, app: App, user_of: UserOf) -> None:
    """Add `leagues` to `server`."""

    @server.tool(
        description="The user's leagues: each one's name, whether it's active, and whether its rules and "
        "their squad are stored. With to alone, it names their league not named yet; with name and to, it "
        "renames one; set_aside keeps a league they've left but stops offering it; bring_back offers it "
        "again. Nothing is deleted. A new league starts with set_league_rules and its name."
    )
    def leagues(
        ctx: Context,
        name: str | None = None,
        to: str | None = None,
        set_aside: str | None = None,
        bring_back: str | None = None,
    ) -> LeaguesResult:
        stores = app.stores
        return change_leagues(
            stores.leagues,
            stores.rules,
            stores.squads,
            user_of(ctx),
            name=name,
            to=to,
            set_aside=set_aside,
            bring_back=bring_back,
        )
