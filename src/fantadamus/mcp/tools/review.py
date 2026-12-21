"""`review_round`: after a round, what the user fielded against the advice, each choice's expected cost and
what it really did, and whether overrides pay off over the season (mvp-review design C8; R1 to R5).

It reads only what a round leaves behind: the decision log, the statistics page before and after the round
(read once more if no read after it is stored), and the facts stored before the lock. What the user fielded
and every review stay in private storage.
"""

from __future__ import annotations

from mcp.server.mcpserver import Context, MCPServer
from pydantic import AwareDatetime

from fantadamus.advice.app import App, UserOf
from fantadamus.advice.leagues import NotChosen, named, which
from fantadamus.advice.review import (
    ReviewResult,
    review_for,
)
from fantadamus.league.squads import MINE


def register(server: MCPServer, app: App, user_of: UserOf) -> None:
    """Add `review_round` to `server`."""

    @server.tool(
        description="After a round, review the user's lineup: what they fielded against the advice, each "
        "choice's expected cost at the lock and what it really did, and whether their overrides pay off "
        "over the season. Pass the round. The first time, pass what they fielded (starters, the bench in "
        "order, captain and vice, by name) or as_advised if they followed the advice; it's kept, so later "
        "calls need only the round. app_total is their real total from their league's app, to check against. "
        "It returns 'fielded' when it needs the lineup, 'choose' for a name that could be two players, "
        "'refused' with the reason, 'not_ready' with when to ask again, or the review, its sources last."
        " With several leagues, pass league; without it, it returns 'league' with their names: ask "
        "which."
    )
    def review_round(
        ctx: Context,
        round: int,
        team: str = MINE,
        as_advised: bool = False,
        starters: list[str] | None = None,
        bench: list[str] | None = None,
        captain: str | None = None,
        vice: str | None = None,
        app_total: float | None = None,
        as_of: AwareDatetime | None = None,
        league: str | None = None,
    ) -> ReviewResult:
        chosen = which(app.stores.leagues, user_of(ctx), league)
        if isinstance(chosen, NotChosen):
            return ReviewResult(status="league", message=chosen.message, leagues=chosen.leagues)
        review = review_for(
            app.advisor(chosen.key),
            app.stores.squads,
            app.stores.fielded,
            app.stores.reviews,
            app.calibrator,
            round=round,
            team=team,
            as_advised=as_advised,
            starters=starters or (),
            bench=bench or (),
            captain=captain,
            vice=vice,
            app_total=app_total,
            as_of=as_of,
            rounds=app.config.rounds,
        )
        return named(review, chosen)
