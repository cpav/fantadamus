"""`set_league_rules`: the user's league rules, set the first time they ask and whenever they change (design
C9; R12.2), with what a lineup needs (mvp-lineup R2); it reads back what's priced and what's left out
(mvp-rules R4.2)."""

from __future__ import annotations

from mcp.server.mcpserver import Context, MCPServer

from fantadamus.advice.app import App, UserOf
from fantadamus.advice.rules import SavedRules, rules_for
from fantadamus.contracts.league import LeagueRules


def register(server: MCPServer, app: App, user_of: UserOf) -> None:
    """Add `set_league_rules` to `server`, storing the rules of the user who asks."""
    stores, clock = app.stores, app.clock

    @server.tool(
        description="Set this user's league rules: one row in `events` for each thing the league scores, "
        "`formula_rules` for modifiers and the captain, and under `lineup` what a lineup needs; a rule that "
        "fits neither goes in `lineup.other_rules`, by name with what it needs. Take the values from the "
        "user, their league profile or their rulebook, never a guess; the setup step offers Classic's "
        "values and ready-made entries. An event left out isn't scored. An impossible value is rejected "
        "with the reason, and nothing is stored. Lineup settings left out keep their stored values. It "
        "returns `priced` and `left_out`: read both back to the user. Rules that change a setting already "
        "stored store nothing and return 'which_league' with what they change: if the user is changing their "
        "league's rules, call again with same_league=true. A user may play several leagues: league names "
        "the one these rules are for, and a name they don't have yet starts a new league with them. Leave "
        "league out when they have one."
    )
    def set_league_rules(
        ctx: Context, rules: LeagueRules, league: str | None = None, same_league: bool = False
    ) -> SavedRules:
        return rules_for(
            stores.leagues,
            stores.rules,
            stores.squads,
            user_of(ctx),
            league,
            rules,
            at=clock(),
            same_league=same_league,
        )
