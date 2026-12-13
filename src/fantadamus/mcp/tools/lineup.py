"""`best_lineup`: "who do I field?" (mvp-lineup design C8; R3, R5, R6.1, R7.1).

The same steps as the other tools come first: the setup step, collecting, and one refresh plan of what's
missing. A lineup is held back only when no number can be given. For a match's odds or lineups it goes ahead
on the best data it has, says which numbers rest on something more basic, and lists what could improve them.
"""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer
from pydantic import AwareDatetime

from fantadamus.advice.advisor import (
    Advisor,
)
from fantadamus.advice.lineup import (
    LineupResult,
    lineup_for,
)
from fantadamus.engine.constants import (
    SIMULATIONS,
)
from fantadamus.league.squads import MINE, SquadStore


def register(server: MCPServer, advisor: Advisor, squads: SquadStore, *, rounds: int = SIMULATIONS) -> None:
    """Add `best_lineup` to `server`. The tests simulate fewer `rounds`, to keep the checks fast."""

    @server.tool(
        description="Pick the eleven, the bench in order and the formation for the next round, from the "
        "stored squad and the league's rules, simulated under the league's real rules. It returns one of: "
        "the setup step (league settings unset: ask the user, then call set_league_rules); 'squad' (no squad "
        "stored: ask the user, then call set_squad); a refresh plan (facts missing or stale: read the listed "
        "pages, submit with the named tools, then call again); or the lineup, with every allowed formation, "
        "who's out or doubtful (with the injured or suspended page's reason and return, and any "
        "disagreement with the outlets), warnings about anything basic and what could improve it. Without a "
        "team it's the "
        "user's own squad. Where the league has a captain, it names the captain and the vice who bring the "
        "most. To price the user's own choice, pass players to start or leave_out of the eleven, a "
        "formation, or a captain (who then starts): it returns that lineup with what it costs against the "
        "advice. as_of replays an earlier question."
    )
    def best_lineup(
        team: str = MINE,
        start: list[str] | None = None,
        leave_out: list[str] | None = None,
        formation: str | None = None,
        captain: str | None = None,
        as_of: AwareDatetime | None = None,
    ) -> LineupResult:
        return lineup_for(
            advisor,
            squads,
            team,
            as_of,
            start=start or (),
            leave_out=leave_out or (),
            formation=formation,
            captain=captain,
            rounds=rounds,
        )
