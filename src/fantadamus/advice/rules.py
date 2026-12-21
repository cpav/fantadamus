"""`set_league_rules`' use case: the user's league rules, stored unless they would replace another league's by
accident (mvp-leagues design C3; R2.1, R2.4)."""

from __future__ import annotations

import datetime as dt
from typing import Literal

from pydantic import BaseModel

from fantadamus.advice.leagues import NotChosen, for_saving
from fantadamus.advice.optional import optional
from fantadamus.contracts.league import LeagueRules
from fantadamus.contracts.types import UtcDatetime
from fantadamus.league.leagues import LeagueStore
from fantadamus.league.rules import RulesStore, differences, left_out, priced, with_stored_lineup
from fantadamus.league.squads import SquadStore


class SavedRules(BaseModel):
    """The rules as stored, and what to read back to the user; or why nothing was stored."""

    status: Literal["stored", "which_league", "league", "name_first", "refused"]
    message: str
    league: str | None = optional()
    """The league they were saved to, once it has a name (mvp-leagues R2.4)."""
    leagues: list[str] | None = optional()
    """With `league`: the user's leagues to choose from."""
    differs: list[str] | None = optional()
    """With `which_league`: the settings the stored rules have that these change."""
    user: str | None = optional()
    saved_at: UtcDatetime | None = optional()
    rules: LeagueRules | None = optional()
    priced: list[str] | None = optional()
    """Every event and formula rule the numbers count, in plain words."""
    left_out: list[str] | None = optional()
    """Rules the league uses that the numbers leave out, each with what it needs."""


def rules_for(
    leagues: LeagueStore,
    store: RulesStore,
    squads: SquadStore,
    player: str,
    named: str | None,
    rules: LeagueRules,
    *,
    at: dt.datetime,
    same_league: bool = False,
) -> SavedRules:
    """`set_league_rules` for `player`: to the league named, added if they don't have it, or to their one
    active league. Naming the league says which it is, so the guard asks only when none is named."""
    chosen = for_saving(leagues, store, squads, player, named, may_add=True)
    if isinstance(chosen, NotChosen):
        return SavedRules(status=chosen.status, message=chosen.message, leagues=chosen.leagues or None)
    return save_rules(
        store, chosen.key, rules, at=at, same_league=same_league or named is not None, league=chosen.name
    )


def save_rules(
    store: RulesStore,
    user: str,
    rules: LeagueRules,
    *,
    at: dt.datetime,
    same_league: bool = False,
    league: str | None = None,
) -> SavedRules:
    """Store `rules` under `user`, the stored lineup settings kept where they give none; unless they change a
    setting already stored and the user hasn't said it's the same league (R2.1). `league` is its name."""
    held = store.get(user)
    given = with_stored_lineup(rules, held.rules if held is not None else None)
    differs = differences(held.rules, given) if held is not None else []
    if differs and not same_league:
        whose = league or "the user's league"
        message = (
            f"Nothing was stored: these rules change {', '.join(differs)} from those of {whose}. If the user "
            "is changing that league's rules, call set_league_rules again with same_league=true. "
            "If they're another league's, ask its name and call it with league set to it: it's added beside "
            "the others."
        )
        return SavedRules(status="which_league", message=message, league=league, differs=differs)
    saved = store.set(user, given, at=at)
    return SavedRules(
        status="stored",
        message=f"Saved the rules to {league}." if league else "Saved the league's rules.",
        league=league,
        user=saved.user,
        saved_at=saved.saved_at,
        rules=saved.rules,
        priced=priced(saved.rules),
        left_out=left_out(saved.rules),
    )
