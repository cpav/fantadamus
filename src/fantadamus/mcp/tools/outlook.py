"""`player_outlook`: one player's forecast for the round, of any role, on the same steps as `compare_players`
(mvp-roles design C10; R5)."""

from __future__ import annotations

from mcp.server.mcpserver import Context, MCPServer
from pydantic import AwareDatetime

from fantadamus.advice.advisor import CompareResult
from fantadamus.advice.app import App, UserOf
from fantadamus.advice.leagues import NotChosen, named, which


def register(server: MCPServer, app: App, user_of: UserOf) -> None:
    """Add `player_outlook` to `server`."""

    @server.tool(
        description='Answer "Will he start? Is he worth it?" for one player of any role for the next round, '
        "from the stored facts. It returns one of: the setup step (no league rules yet: ask the user, then "
        "call set_league_rules); candidates (the name matches several players: ask which); a refresh plan "
        "(facts missing or stale: read the listed pages, submit with the named tools, then call again); or "
        "'outlook', his chance of starting with each outlet's view and his rivals, what he's worth if he "
        "starts, his chance to score or a keeper's clean sheet, his form and match, his club's rest days "
        "(say its line, as context that moves no number), a desk's claim about how it rates him (raters, "
        "context too), how it has moved, when it was updated and the "
        "sources. Set odds_unavailable only after looking for the match odds on the listed pages and finding "
        "none. His value.scoreline is what his match's expected goals, measured from his club's usual "
        "(club_scored_per_match, club_conceded_per_match), add to or take from his rating: when it isn't 0, "
        "say it in points as the fixture's part of his rating. as_of replays an earlier question."
        " With several leagues, pass league; without it, it returns 'league' with their names: ask "
        "which."
    )
    def player_outlook(
        ctx: Context,
        player: str,
        as_of: AwareDatetime | None = None,
        odds_unavailable: bool = False,
        league: str | None = None,
    ) -> CompareResult:
        chosen = which(app.stores.leagues, user_of(ctx), league)
        if isinstance(chosen, NotChosen):
            return CompareResult(status="league", message=chosen.message, leagues=chosen.leagues)
        answer = app.advisor(chosen.key).outlook(player, as_of=as_of, odds_unavailable=odds_unavailable)
        return named(answer, chosen)
