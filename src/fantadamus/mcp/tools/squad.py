"""`set_squad`: the user's players, or a league-mate's, stored by player ID (mvp-lineup design C3; R1)."""

from __future__ import annotations

from mcp.server.mcpserver import Context, MCPServer

from fantadamus.advice.app import App, UserOf
from fantadamus.advice.squad import (
    SquadResult,
    store_squad,
)
from fantadamus.league.squads import MINE


def register(server: MCPServer, app: App, user_of: UserOf) -> None:
    """Add `set_squad` to `server`."""

    @server.tool(
        description="Store the user's squad, by the players' names, replacing the one stored under that "
        "team. A name can give its club in brackets, as in 'Rossi (Inter)', which helps when two players "
        "share a name. Without a team it's the user's own squad; with a team name, it's a league-mate's, "
        "kept apart. It stores everyone or nobody: if a name matches several players or none, it returns "
        "each such name with the players it could be, so ask the user and call it again with every player. "
        "An own squad sharing fewer than half its players with the stored one stores nothing and returns "
        "'which_league': call again with same_league=true only if it's the same team, rebuilt."
    )
    def set_squad(
        ctx: Context, players: list[str], team: str = MINE, same_league: bool = False
    ) -> SquadResult:
        return store_squad(
            app.advisor(user_of(ctx)), app.stores.squads, players, team, same_league=same_league
        )
