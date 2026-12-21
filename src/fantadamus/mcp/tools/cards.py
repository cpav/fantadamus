"""`match_card`: one fixture on one screen, from the same facts and values as every other answer (mvp-cards
design C5; R1, R4.5, R4.6, R6.1).

It gathers every known player of both clubs at once, as a lineup gathers a squad, and prices each one the way
`player_outlook` does. Missing lineups or odds don't stop a card: it gives what's known and lists what could
make it better. A card at the clock's time is logged for the calibration; a replay isn't. A match of a round
whose deadline has passed is shown as it stood then, since the collector has moved on to the next round.
"""

from __future__ import annotations

from mcp.server.mcpserver import Context, MCPServer
from pydantic import AwareDatetime

from fantadamus.advice.app import App, UserOf
from fantadamus.advice.cards import (
    CardResult,
    OverviewResult,
    card_for,
    overview_for,
)
from fantadamus.advice.leagues import NotChosen, named, which
from fantadamus.league.squads import MINE


def register(server: MCPServer, app: App, user_of: UserOf) -> None:
    """Add `match_card` and `round_overview` to `server`."""

    @server.tool(
        description="The next round at a glance, team-level only. In this order: the round and its deadline"
        " (Rome time); then one line per fixture in kickoff order: the match and its kickoff, "
        "the favourite and its chance and the draw, both sides' expected goals and clean "
        "sheets, and three goals or more where the odds price it; last, its sources. Use it for a question "
        "across the round (where are the goals, which keepers are safest), then offer match_card for "
        "any fixture. It returns 'overview', or 'refresh' when the round's fixtures aren't "
        "known yet; 'improve' lists what could make it better. as_of replays an earlier time."
    )
    def round_overview(ctx: Context, as_of: AwareDatetime | None = None) -> OverviewResult:
        return overview_for(app.advisor(user_of(ctx)), as_of=as_of)

    @server.tool(
        description="One fixture of the next round on one screen: name one club, or both. In this order: "
        "the context line (the match, its kickoff and the round's deadline in Rome time, when "
        "the facts were updated); the user's players in the match first (yours), with what each"
        " is worth; the match in numbers (each side's chance to win and the draw, expected "
        "goals, clean sheets, three goals or more and both teams to score where the odds price "
        "them, how far apart the odds pages are); each side's season so far (goals per match, "
        "its record and last five results, oldest first: context that should never move a "
        "number); each side's rest days (its line: its matches before and after this one in any "
        "competition, and whether one is European within three days; context too); each side's likely "
        "eleven with how sure it is, its disputed places naming the"
        " outlets that disagree, and who's out, said as 'listed as out by 3 outlets', never "
        "'injured', unless the injured or suspended page gives his reason and return: then say them, "
        "and any disagreement; one booking from a ban, where marked; a rater's claim about a player "
        "(raters), as context; the penalty takers with their "
        "record; the likeliest scorers, by p_scores_in_match (his chance of scoring in the match, "
        "starting or coming on; p_scores elsewhere is the chance if he starts); rotation "
        "risks. Sources at the bottom. Round chances the way people say them. Without stored "
        "league rules the points are Classic's (classic_rules): say so. 'improve' lists what "
        "could make it better: read with read_page, submit, ask again. Other statuses: "
        "'no_match', 'refused' (an unknown club, or two that don't meet) and 'refresh' (the "
        "round's fixtures aren't known yet). A match of a round past its deadline comes as it "
        "stood then (past_deadline): say so. Players are named once in players, and by "
        "player_id elsewhere. Pass team for a league-mate's squad; as_of replays an earlier "
        "time."
        " With several leagues, pass league; without it, it returns 'league' with their names: ask "
        "which."
    )
    def match_card(
        ctx: Context,
        club: str,
        other_club: str | None = None,
        team: str = MINE,
        as_of: AwareDatetime | None = None,
        league: str | None = None,
    ) -> CardResult:
        chosen = which(app.stores.leagues, user_of(ctx), league)
        if isinstance(chosen, NotChosen):
            return CardResult(status="league", message=chosen.message, leagues=chosen.leagues)
        advisor = app.advisor(chosen.key)
        card = card_for(advisor, app.stores.squads, club, other_club, team=team, as_of=as_of)
        return named(card, chosen)
