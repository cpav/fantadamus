"""`set_squad`: the user's players, or a league-mate's, stored by player ID (mvp-lineup design C3; R1)."""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from fantadamus.advice.advisor import Advisor
from fantadamus.advice.squad import (
    SquadResult,
    store_squad,
)
from fantadamus.league.squads import MINE, SquadStore


def register(server: MCPServer, advisor: Advisor, store: SquadStore) -> None:
    """Add `set_squad` to `server`."""

    @server.tool(
        description="Store the user's squad, by the players' names, replacing the one stored under that "
        "team. A name can give its club in brackets, as in 'Rossi (Inter)', which helps when two players "
        "share a name. Without a team it's the user's own squad; with a team name, it's a league-mate's, "
        "kept apart. It stores everyone or nobody: if a name matches several players or none, it returns "
        "each such name with the players it could be, so ask the user and call it again with every player."
    )
    def set_squad(players: list[str], team: str = MINE) -> SquadResult:
        return store_squad(advisor, store, players, team)
