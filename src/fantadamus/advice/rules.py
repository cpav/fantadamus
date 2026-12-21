"""`set_league_rules`' use case: the user's league rules, stored unless they would replace another league's by
accident (mvp-leagues design C3; R2.1, R2.4)."""

from __future__ import annotations

import datetime as dt
from typing import Literal

from pydantic import BaseModel

from fantadamus.advice.optional import optional
from fantadamus.contracts.league import LeagueRules
from fantadamus.contracts.types import UtcDatetime
from fantadamus.league.rules import RulesStore, differences, left_out, priced, with_stored_lineup

ONE_LEAGUE = (
    "Fantadamus keeps one league per user for now: saving another league's would replace this one, so tell "
    "the user and store nothing."
)


class SavedRules(BaseModel):
    """The rules as stored, and what to read back to the user; or why nothing was stored."""

    status: Literal["stored", "which_league"]
    message: str
    differs: list[str] | None = optional()
    """With `which_league`: the settings the stored rules have that these change."""
    user: str | None = optional()
    saved_at: UtcDatetime | None = optional()
    rules: LeagueRules | None = optional()
    priced: list[str] | None = optional()
    """Every event and formula rule the numbers count, in plain words."""
    left_out: list[str] | None = optional()
    """Rules the league uses that the numbers leave out, each with what it needs."""


def save_rules(
    store: RulesStore, user: str, rules: LeagueRules, *, at: dt.datetime, same_league: bool = False
) -> SavedRules:
    """Store `rules` for `user`, the stored lineup settings kept where they give none; unless they change a
    setting already stored and the user hasn't said it's the same league (R2.1)."""
    held = store.get(user)
    given = with_stored_lineup(rules, held.rules if held is not None else None)
    differs = differences(held.rules, given) if held is not None else []
    if differs and not same_league:
        message = (
            f"Nothing was stored: these rules change {', '.join(differs)} from the ones stored. If the user "
            "is changing their league's rules, call set_league_rules again with same_league=true. "
            f"{ONE_LEAGUE}"
        )
        return SavedRules(status="which_league", message=message, differs=differs)
    saved = store.set(user, given, at=at)
    return SavedRules(
        status="stored",
        message="Saved the league's rules.",
        user=saved.user,
        saved_at=saved.saved_at,
        rules=saved.rules,
        priced=priced(saved.rules),
        left_out=left_out(saved.rules),
    )
