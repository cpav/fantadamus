"""The submit tools: Claude reads an approved page and submits what it says (ADR-0005; design C2, C3).

Each tool takes the page's facts as its contract, so Claude sees the schema, plus where and when the page was
read. A rejected submission (a contract or quality rule, a host off the allowlist, an unknown club) is an
error whose text says why, and nothing is stored.
"""

from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import AwareDatetime

from fantadamus.advice.app import App, UserOf
from fantadamus.contracts.base import Contract
from fantadamus.contracts.xy.fixtures import FixturesPayload, OtherFixturesPayload
from fantadamus.contracts.xy.lineups import OfficialLineupPayload, OutletLineupPayload, ProbableLineupPayload
from fantadamus.contracts.xy.odds import MatchOddsPayload
from fantadamus.contracts.xy.ratings import RatingsPayload
from fantadamus.contracts.xy.season import PenaltyTakersPayload, PlayerSeasonPayload, TeamSeasonPayload
from fantadamus.contracts.xy.unavailable import InjuriesPayload, SuspensionsPayload
from fantadamus.domains import facts
from fantadamus.domains.availability.silver import (
    INJURIES,
    LINEUP_VIEWS,
    OFFICIAL_LINEUPS,
    OUTLET_VIEWS,
    SUSPENSIONS,
)
from fantadamus.domains.facts import Domain, Receipt
from fantadamus.domains.fixtures.silver import FIXTURES, OTHER_FIXTURES
from fantadamus.domains.odds.silver import ODDS
from fantadamus.domains.ratings.silver import MATCH_RATINGS
from fantadamus.domains.season.silver import PENALTY_TAKERS, PLAYER_SEASONS, TEAM_SEASONS

PROVENANCE = (
    "`source_url` is the page you read, which must be on the reading list; `captured_at` is when you read it "
    "and `published_at` when the page was published, if it says, both with a time zone. Write names as the "
    "page writes them. A rejected submission stores nothing and the error says why."
)


def register(server: MCPServer, app: App, user_of: UserOf) -> None:
    """Add the submit tools to `server`, storing into the application's lake as the user who submits."""
    store, hosts, clock, clubs = app.stores.lake, app.config.allowed_hosts, app.clock, app.config.clubs

    def submit(
        submitted_by: str,
        domain: Domain[Any, Any],
        payload: Contract,
        source_url: str,
        captured_at: AwareDatetime,
        published_at: AwareDatetime | None,
    ) -> Receipt:
        try:
            return facts.submit(
                store,
                domain,
                payload,
                source_url=source_url,
                captured_at=captured_at,
                published_at=published_at,
                allowed_hosts=hosts,
                clock=clock,
                submitted_by=submitted_by,
                clubs=clubs,
            )
        except ValueError as rejection:  # the reason reaches Claude; other errors stay on the server
            raise ToolError(str(rejection)) from rejection

    @server.tool(
        description="Submit one round's matches and kickoff times from Fantacalcio.it's Serie A calendar "
        "(or Wikipedia's season page). Pages show Italian time: give each kickoff with its offset, +01:00 in "
        'winter and +02:00 in summer. Shape: {"round": 10, "matches": [{"home": "Milan", '
        '"away": "Inter", "kickoff_at": "2026-10-31T20:45:00+01:00"}, ...]}. ' + PROVENANCE
    )
    def submit_fixtures(
        ctx: Context,
        payload: FixturesPayload,
        source_url: str,
        captured_at: AwareDatetime,
        published_at: AwareDatetime | None = None,
    ) -> Receipt:
        return submit(user_of(ctx), FIXTURES, payload, source_url, captured_at, published_at)

    @server.tool(
        description="Submit one competition's matches from its Wikipedia page: the Champions League's, "
        "Europa League's or Conference League's, or the Coppa Italia's. Give every match with a fixed date, "
        "a kickoff and both clubs; leave out one still waiting for a draw. Kickoffs are in Italian time: "
        'give each with its offset. Shape: {"competition": "Champions League", "matches": [{"home": "Inter", '
        '"away": "Ajax", "kickoff_at": "2026-09-16T21:00:00+02:00"}, ...]}. ' + PROVENANCE
    )
    def submit_other_fixtures(
        ctx: Context,
        payload: OtherFixturesPayload,
        source_url: str,
        captured_at: AwareDatetime,
        published_at: AwareDatetime | None = None,
    ) -> Receipt:
        return submit(user_of(ctx), OTHER_FIXTURES, payload, source_url, captured_at, published_at)

    @server.tool(
        description="Submit the whole of Fantacalcio.it's injured page at once (only the newest submission "
        "counts): each club's injured players. For each, read "
        "his sentence into: the kind (muscle, knock, fracture, ligament, surgery, illness, 'national team' "
        "for an injury with his national team, else other), the body part where it says (thigh, calf, knee, "
        "ankle, adductor, hamstring, foot, shoulder, back, other), and when he's back: a window, as "
        "back_from and back_until ('dalla fine di novembre' is the 21st to the 30th), or to_be_assessed for "
        "'da valutare'. Leave out what the sentence doesn't say; never copy the sentence. Shape: "
        '{"clubs": [{"club": "Inter", "players": [{"name": "Rossi", "kind": "muscle", "body_part": '
        '"hamstring", "back_from": "2026-11-21", "back_until": "2026-11-30"}]}, ...]}. ' + PROVENANCE
    )
    def submit_injuries(
        ctx: Context,
        payload: InjuriesPayload,
        source_url: str,
        captured_at: AwareDatetime,
        published_at: AwareDatetime | None = None,
    ) -> Receipt:
        return submit(user_of(ctx), INJURIES, payload, source_url, captured_at, published_at)

    @server.tool(
        description="Submit the whole page at once (only the newest submission counts): each club's banned "
        "players, with the rounds they miss where the page names them, "
        "and those one booking from a ban (diffidati), from Fantacalcio.it's squalificati-e-diffidati page. "
        'Shape: {"clubs": [{"club": "Inter", "banned": [{"name": "Rossi", "rounds": [12]}], "one_booking": '
        '["Bianchi"]}, ...]}. ' + PROVENANCE
    )
    def submit_suspensions(
        ctx: Context,
        payload: SuspensionsPayload,
        source_url: str,
        captured_at: AwareDatetime,
        published_at: AwareDatetime | None = None,
    ) -> Receipt:
        return submit(user_of(ctx), SUSPENSIONS, payload, source_url, captured_at, published_at)

    @server.tool(
        description="Submit a round's ratings from Fantacalcio-Online's round ratings page: for each match, "
        "each player who played with his club, role, whether he came on, his minutes where the page says, "
        "and each desk's base rating without bonuses (Fantacalcio.it, Roma, Torino): a number, or null for "
        '\'s.v.\'; leave out a desk that shows a dash. Shape: {"round": 11, "matches": [{"home": '
        '"Inter", "away": "Milan", "players": [{"club": "Inter", "name": "ROSSI M.", "role": "D", '
        '"ratings": [{"desk": "Fantacalcio.it", "rating": 6.5}]}]}]}. ' + PROVENANCE
    )
    def submit_ratings(
        ctx: Context,
        payload: RatingsPayload,
        source_url: str,
        captured_at: AwareDatetime,
        published_at: AwareDatetime | None = None,
    ) -> Receipt:
        return submit(user_of(ctx), MATCH_RATINGS, payload, source_url, captured_at, published_at)

    @server.tool(
        description="Submit a player's Serie A season so far from his Fantacalcio.it profile: appearances, "
        "rated appearances, media voto, goals, assists, yellow cards, penalties and roles. " + PROVENANCE
    )
    def submit_player_season(
        ctx: Context,
        payload: PlayerSeasonPayload,
        source_url: str,
        captured_at: AwareDatetime,
        published_at: AwareDatetime | None = None,
    ) -> Receipt:
        return submit(user_of(ctx), PLAYER_SEASONS, payload, source_url, captured_at, published_at)

    @server.tool(
        description="Submit the Serie A table from Fantacalcio.it's classifica (or Wikipedia's season page): "
        "each club's matches played and goals for and against, and its wins, draws and losses (V, P, S) when "
        'the page shows them. Shape: {"teams": [{"club": "Inter", "played": 9, "goals_for": 25, '
        '"goals_against": 10, "wins": 8, "draws": 1, "losses": 0}, ...]}. ' + PROVENANCE
    )
    def submit_team_season(
        ctx: Context,
        payload: TeamSeasonPayload,
        source_url: str,
        captured_at: AwareDatetime,
        published_at: AwareDatetime | None = None,
    ) -> Receipt:
        return submit(user_of(ctx), TEAM_SEASONS, payload, source_url, captured_at, published_at)

    @server.tool(
        description="Submit each club's penalty takers, first choice first, from Fantacalcio.it's "
        'rigoristi page. Shape: {"clubs": [{"club": "Inter", "takers": [first choice, second, '
        "...]}, ...]}. " + PROVENANCE
    )
    def submit_penalty_takers(
        ctx: Context,
        payload: PenaltyTakersPayload,
        source_url: str,
        captured_at: AwareDatetime,
        published_at: AwareDatetime | None = None,
    ) -> Receipt:
        return submit(user_of(ctx), PENALTY_TAKERS, payload, source_url, captured_at, published_at)

    @server.tool(
        description="Submit one outlet's probable lineups for one match, from Fantacalcio.it's probabili "
        "formazioni, Fantacalcio-Online's or SOS Fanta's page: each team's 11 expected starters, the "
        "ballottaggi with their percentages, the bench and the unavailable players. Submit each outlet "
        'separately, naming it in `outlet`. Shape: {"outlet": "Fantacalcio.it", "home": "Milan", '
        '"away": "Inter", "home_team": {"starters": [the 11 names], "ballottaggi": [{"players": '
        '[{"name": "A", "percent": 60}, {"name": "B", "percent": 40}]}], "bench": [names], '
        '"unavailable": [names]}, "away_team": {the same}}. A percentage next to a starter is his '
        "ballottaggio share: keep him among the 11 and add the ballottaggio with the rival the page names. "
        + PROVENANCE
    )
    def submit_probable_lineups(
        ctx: Context,
        payload: ProbableLineupPayload,
        source_url: str,
        captured_at: AwareDatetime,
        published_at: AwareDatetime | None = None,
    ) -> Receipt:
        return submit(user_of(ctx), LINEUP_VIEWS, payload, source_url, captured_at, published_at)

    @server.tool(
        description="Submit the official lineups of one match, from Fantacalcio.it's or SOS Fanta's "
        "formazioni ufficiali article, out about an hour before kickoff: both teams' starters and "
        'benches. Shape: {"home": "Milan", "away": "Inter", "home_team": {"starters": '
        '[the 11 names], "bench": [names]}, "away_team": {the same}}. ' + PROVENANCE
    )
    def submit_official_lineup(
        ctx: Context,
        payload: OfficialLineupPayload,
        source_url: str,
        captured_at: AwareDatetime,
        published_at: AwareDatetime | None = None,
    ) -> Receipt:
        return submit(user_of(ctx), OFFICIAL_LINEUPS, payload, source_url, captured_at, published_at)

    @server.tool(
        description="Submit one bookmaker's decimal odds for one match from a betting preview "
        "(livetipsportal, Jamma): 1X2 and, if shown, over/under 2.5 and goal/no goal. " + PROVENANCE
    )
    def submit_match_odds(
        ctx: Context,
        payload: MatchOddsPayload,
        source_url: str,
        captured_at: AwareDatetime,
        published_at: AwareDatetime | None = None,
    ) -> Receipt:
        return submit(user_of(ctx), ODDS, payload, source_url, captured_at, published_at)

    @server.tool(
        description="Submit one outlet's chance of starting for each player of one match, as a page shows "
        "it, e.g. Fantacalcio-Online's round page with Fantacalcio.it, Gazzetta, SOS Fanta and Sky side by "
        'side: submit each outlet separately, never the page\'s own average. Shape: {"outlet": "Gazzetta", '
        '"home": "Milan", "away": "Inter", "home_team": {"players": [{"name": "A", "role": "A", "percent": '
        '90}, ...], "unavailable": [names]}, "away_team": {the same}}. ' + PROVENANCE
    )
    def submit_outlet_lineup(
        ctx: Context,
        payload: OutletLineupPayload,
        source_url: str,
        captured_at: AwareDatetime,
        published_at: AwareDatetime | None = None,
    ) -> Receipt:
        return submit(user_of(ctx), OUTLET_VIEWS, payload, source_url, captured_at, published_at)
