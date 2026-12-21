"""Which of a player's leagues a question is for, and the `leagues` tool's use case (mvp-leagues design C2,
C4; R1.3, R1.4, R3.1 to R3.5).

A league-dependent tool asks `which` before it builds the advisor: with one active league nothing changes;
with several and none named, it gives no number and names the leagues for Claude to ask. A tool that saves
asks `for_saving`, which may also add a league or name the first."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel

from fantadamus.league.leagues import League, LeagueError, LeagueStore
from fantadamus.league.rules import RulesStore
from fantadamus.league.squads import MINE, SquadStore


@dataclass(frozen=True)
class Chosen:
    key: str
    """What the league is stored under: the advisor's user."""
    name: str | None
    several: bool
    """Whether the player has several active leagues, so that each answer names its league (R3.5)."""

    @property
    def named(self) -> str | None:
        """The league's name, for an answer that names it: only when the player has several."""
        return self.name if self.several else None


@dataclass(frozen=True)
class NotChosen:
    status: Literal["league", "name_first", "refused"]
    message: str
    leagues: list[str]
    """The player's active leagues by name, to choose from."""


def _names(leagues: list[League]) -> list[str]:
    return [league.name or "the league not named yet" for league in leagues if league.active]


def _listed(names: list[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} or {names[-1]}"


def which(store: LeagueStore, player: str, named: str | None) -> Chosen | NotChosen:
    """The league a question is for: the one named, or the player's one active league (R3.2 to R3.4). Never
    the nearest name."""
    leagues = store.leagues(player)
    active = [league for league in leagues if league.active]
    names = _names(leagues)
    several = len(active) > 1
    if named is None or not named.strip():
        if not several:
            return Chosen(active[0].key, active[0].name, several=False)
        message = (
            f"No number yet: the user has {len(active)} leagues, {_listed(names)}. Ask which one this is "
            "for, then call again with league set to it, and keep their choice for the rest of the "
            "conversation."
        )
        return NotChosen("league", message, names)
    found = store.find(player, named)
    if found is None:
        if all(league.name is None for league in leagues):
            message = (
                f"The user's league has no name yet. If it's {named}, name it with leagues(to='{named}') "
                "and ask again; if it's another league, set its rules up first, with set_league_rules and "
                "league set to its name."
            )
        else:
            message = (
                f"The user has no league called {named}: theirs are {_listed(names)}. Ask which they mean."
            )
        return NotChosen("league", message, names)
    if not found.active:
        message = (
            f"{found.name} is set aside. Bring it back with leagues(bring_back='{found.name}') to ask about "
            f"it, or ask about {_listed(names)}."
        )
        return NotChosen("league", message, names)
    return Chosen(found.key, found.name, several=several)


def named[M: BaseModel](result: M, chosen: Chosen) -> M:
    """`result`, naming its league when the user has several (R3.5); otherwise as it was (R5.2)."""
    return result if chosen.named is None else result.model_copy(update={"league": chosen.named})


def _empty(key: str, rules: RulesStore, squads: SquadStore) -> bool:
    return rules.get(key) is None and squads.get(key, MINE) is None


def for_saving(
    store: LeagueStore,
    rules: RulesStore,
    squads: SquadStore,
    player: str,
    named: str | None,
    *,
    may_add: bool,
) -> Chosen | NotChosen:
    """The league rules or a squad are saved to: the one named, or the player's one active league (R1.3,
    R2.1, R2.2). A league starts with its rules: only they (`may_add`) add a league the player doesn't have,
    so that a misspelt name never starts one with a squad."""
    leagues = store.leagues(player)
    if named is None or not named.strip():
        chosen = which(store, player, None)
        if isinstance(chosen, NotChosen):
            message = (
                f"Nothing was stored: the user has {len(chosen.leagues)} leagues, {_listed(chosen.leagues)}. "
                "Ask which league this is for, then call again with league set to it."
            )
            return NotChosen("league", message, chosen.leagues)
        return chosen
    found = store.find(player, named)
    if found is not None:
        if not found.active:
            message = (
                f"Nothing was stored: {found.name} is set aside. Bring it back with leagues(bring_back=...)."
            )
            return NotChosen("league", message, _names(leagues))
        return Chosen(found.key, found.name, several=sum(league.active for league in leagues) > 1)
    if not may_add:
        message = (
            f"Nothing was stored: the user has no league called {named}. If it's a new league, save its "
            f"rules first, with set_league_rules and league set to {named}; theirs are "
            f"{_listed(_names(leagues))}."
        )
        return NotChosen("league", message, _names(leagues))
    unnamed = next((league for league in leagues if league.name is None), None)
    try:
        if unnamed is not None and _empty(unnamed.key, rules, squads):
            league = store.name(player, unnamed.key, named)  # nothing stored there yet: it becomes this one
        elif unnamed is not None:
            message = (
                f"Nothing was stored: {named} would be the user's second league, and the one stored so far "
                "has no name. Ask the user for its name, name it with leagues(to=...), then call again."
            )
            return NotChosen("name_first", message, [])
        else:
            league = store.add(player, named)
    except LeagueError as error:
        return NotChosen("refused", f"Nothing was stored: {error}", _names(leagues))
    after = store.leagues(player)
    return Chosen(league.key, league.name, several=sum(league.active for league in after) > 1)


class LeagueView(BaseModel):
    name: str | None
    active: bool
    rules: bool
    """Whether its rules are stored."""
    squad: bool
    """Whether the user's own squad in it is stored."""


class LeaguesResult(BaseModel):
    status: Literal["leagues", "refused"]
    message: str
    leagues: list[LeagueView] = []


def _views(store: LeagueStore, rules: RulesStore, squads: SquadStore, player: str) -> list[LeagueView]:
    return [
        LeagueView(
            name=league.name,
            active=league.active,
            rules=rules.get(league.key) is not None,
            squad=squads.get(league.key, MINE) is not None,
        )
        for league in store.leagues(player)
    ]


def change_leagues(
    store: LeagueStore,
    rules: RulesStore,
    squads: SquadStore,
    player: str,
    *,
    name: str | None = None,
    to: str | None = None,
    set_aside: str | None = None,
    bring_back: str | None = None,
) -> LeaguesResult:
    """List the player's leagues, after naming the first (`to`), renaming one (`name` and `to`), setting one
    aside or bringing one back (R1.3, R1.4). Nothing is ever deleted."""
    try:
        if to is not None and name is not None:
            done = f"Renamed {name} to {store.rename_league(player, name, to).name}."
        elif to is not None:
            unnamed = next((league for league in store.leagues(player) if league.name is None), None)
            if unnamed is None:
                raise LeagueError("Every league has a name: to rename one, give its name and the new one.")
            done = f"Named the user's league {store.name(player, unnamed.key, to).name}."
        elif set_aside is not None:
            done = f"Set {store.set_aside(player, set_aside).name} aside; it's kept, and can be brought back."
        elif bring_back is not None:
            done = f"Brought {store.bring_back(player, bring_back).name} back."
        else:
            done = "The user's leagues."
    except LeagueError as error:
        return LeaguesResult(
            status="refused", message=str(error), leagues=_views(store, rules, squads, player)
        )
    return LeaguesResult(status="leagues", message=done, leagues=_views(store, rules, squads, player))
