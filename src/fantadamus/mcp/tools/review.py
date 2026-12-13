"""`review_round`: after a round, what the user fielded against the advice, each choice's expected cost and
what it really did, and whether overrides pay off over the season (mvp-review design C8; R1 to R5).

It reads only what a round leaves behind: the decision log, the statistics page before and after the round
(read once more if no read after it is stored), and the facts stored before the lock. What the user fielded
and every review stay in private storage.
"""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer
from pydantic import AwareDatetime

from fantadamus.advice.advisor import Advisor
from fantadamus.advice.calibrate import Calibrator
from fantadamus.advice.review import (
    ReviewResult,
    review_for,
)
from fantadamus.engine.constants import SIMULATIONS
from fantadamus.lake.review_log import ReviewLog
from fantadamus.league.fielded import FieldedStore
from fantadamus.league.squads import MINE, SquadStore


def register(
    server: MCPServer,
    advisor: Advisor,
    squads: SquadStore,
    fielded: FieldedStore,
    calibrator: Calibrator,
    reviews: ReviewLog,
    *,
    rounds: int = SIMULATIONS,
) -> None:
    """Add `review_round` to `server`."""

    @server.tool(
        description="After a round, review the user's lineup: what they fielded against the advice, each "
        "choice's expected cost at the lock and what it really did, and whether their overrides pay off "
        "over the season. Pass the round. The first time, pass what they fielded (starters, the bench in "
        "order, captain and vice, by name) or as_advised if they followed the advice; it's kept, so later "
        "calls need only the round. app_total is their real total from their league's app, to check against. "
        "It returns 'fielded' when it needs the lineup, 'choose' for a name that could be two players, "
        "'refused' with the reason, 'not_ready' with when to ask again, or the review, its sources last."
    )
    def review_round(
        round: int,
        team: str = MINE,
        as_advised: bool = False,
        starters: list[str] | None = None,
        bench: list[str] | None = None,
        captain: str | None = None,
        vice: str | None = None,
        app_total: float | None = None,
        as_of: AwareDatetime | None = None,
    ) -> ReviewResult:
        return review_for(
            advisor,
            squads,
            fielded,
            reviews,
            calibrator,
            round=round,
            team=team,
            as_advised=as_advised,
            starters=starters or (),
            bench=bench or (),
            captain=captain,
            vice=vice,
            app_total=app_total,
            as_of=as_of,
            rounds=rounds,
        )
