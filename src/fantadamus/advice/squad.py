"""`set_squad`: the user's players, or a league-mate's, stored by player ID (mvp-lineup design C3; R1)."""

from __future__ import annotations

import datetime as dt
from collections import Counter
from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel

from fantadamus.advice.advisor import Advisor, RefreshItem
from fantadamus.advice.optional import optional
from fantadamus.contracts.types import Role
from fantadamus.core.names import name_key
from fantadamus.core.roles import ROLES
from fantadamus.domains.facts import latest_by
from fantadamus.domains.freshness import FACTS_WINDOW
from fantadamus.domains.players.resolve import KnownPlayer
from fantadamus.domains.season.gold import known_players
from fantadamus.domains.season.silver import PlayerSeasonRow, read_player_seasons
from fantadamus.league.squads import MINE, SquadPlayer, SquadStore, cannot_field, match_squad, shared


class SquadResult(BaseModel):
    status: Literal["stored", "choose", "refresh", "which_league", "league"]
    message: str
    team: str
    league: str | None = optional()
    """The league it was saved to, once it has a name (mvp-leagues R2.4)."""
    leagues: list[str] | None = optional()
    """With `league`: the user's leagues to choose from."""
    by_role: dict[Role, list[SquadPlayer]] = {}
    unresolved: dict[str, list[KnownPlayer]] = {}
    """Each name that failed, with the players it could be: none if nobody matched, one if he's listed
    twice."""
    warnings: list[str] = []
    refresh: list[RefreshItem] = []


def _seasons(advisor: Advisor, now: dt.datetime) -> list[PlayerSeasonRow]:
    return read_player_seasons(advisor.lake, now - FACTS_WINDOW, now)


def store_squad(
    advisor: Advisor,
    store: SquadStore,
    players: Sequence[str],
    team: str,
    *,
    same_league: bool = False,
    league: str | None = None,
) -> SquadResult:
    """Store the squad if every name finds its one player; otherwise store nothing and say which didn't."""
    now = advisor.clock().astimezone(dt.UTC)
    rows = _seasons(advisor, now)
    if not known_players(rows, now) and advisor.collect_now({"player_season"}, now) is not None:
        now = advisor.clock().astimezone(dt.UTC)
        rows = _seasons(advisor, now)
    known = known_players(rows, now)
    if not known:
        item = advisor.refresh_item("player_season", "missing", "every player's season figures")
        message = "No player is known yet. Read their season figures as this item says, then call set_squad."
        return SquadResult(status="refresh", message=message, team=team, refresh=[item])
    match = match_squad(players, known, advisor.clubs)
    if match.unresolved:
        return SquadResult(
            status="choose",
            message="Nothing was stored. Ask the user which player each of these names means, then call "
            "set_squad again with every player. A name can give its club in brackets, as in 'Rossi (Inter)'.",
            team=team,
            unresolved=match.unresolved,
        )
    forms = latest_by(rows, now, key=lambda row: row.player_id)
    squad = [
        SquadPlayer(
            player_id=player.player_id,
            name=player.name,
            club=advisor.clubs.names[player.club],
            role=forms[player.player_id].role,
        )
        for player in match.players
    ]
    rules = advisor.rules.get(advisor.user)
    formations = (rules.rules.lineup.formations or []) if rules and rules.rules.lineup else []
    return save_squad(
        store,
        advisor.user,
        team,
        squad,
        same_league=same_league,
        at=now,
        formations=formations,
        league=league,
    )


def save_squad(
    store: SquadStore,
    user: str,
    team: str,
    squad: Sequence[SquadPlayer],
    *,
    same_league: bool,
    at: dt.datetime,
    formations: Sequence[str] = (),
    league: str | None = None,
) -> SquadResult:
    """Store the squad, unless it's the user's own and shares fewer than half its players with the one stored,
    and the user hasn't said it's the same team (mvp-leagues R2.2). `league` is the league's name."""
    held = store.get(user, MINE) if name_key(team) == MINE else None
    common = shared(held, squad) if held is not None else len(squad)
    if not same_league and 2 * common < len(squad):
        message = (
            f"Nothing was stored: this squad shares {common} of its {len(squad)} players with the user's "
            f"squad stored in {league or 'their league'}. If it's the same team, rebuilt, call set_squad "
            "again with same_league=true. If it's their team in another league, ask its name and call it "
            "with league set to it; a new league starts with its rules, saved first."
        )
        return SquadResult(status="which_league", message=message, team=team, league=league)
    stored = store.set(user, team, squad, at=at)
    by_role = {role: [player for player in squad if player.role == role] for role in ROLES}
    return SquadResult(
        status="stored",
        message=f"Stored {len(squad)} players for {stored.team}" + (f" in {league}." if league else "."),
        team=stored.team,
        league=league,
        by_role={role: found for role, found in by_role.items() if found},
        warnings=cannot_field(formations, Counter(player.role for player in squad)),
    )
