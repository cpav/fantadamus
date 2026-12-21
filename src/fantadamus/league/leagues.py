"""Each player's leagues: their names and the keys they're stored under, kept privately (mvp-leagues design
C1; R1, R5.1).

Every store takes one key as its user: the rules, the squads, the fielded lineups and each log line. A league
is stored under such a key: a player's first league under the player's own, so that nothing stored before
leagues existed moves, and each further league under `<player>--<n>`, `n` from 2 and never used twice. One
index per player, `<player>-leagues.json`, holds the leagues' names; a player without one has one league,
not named, under their key. A league's name is personal data, like a team's: it never goes in a key or a
file's name."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from pydantic import BaseModel

from fantadamus.core.names import name_key
from fantadamus.lake.files import Files, LocalFiles, update
from fantadamus.league.rules import user_file

SEPARATOR = "--"
"""Between a player and a league's number in a league's key; a player's own name never has it."""
MOST_ACTIVE = 5
"""Active leagues a player may keep: each is a lineup to simulate in every alert check (R1.5)."""


class League(BaseModel):
    key: str
    """What its rules, squads, lineups and log lines are stored under."""
    name: str | None = None
    """As the player wrote it; only a player's first league may have none (R1.3)."""
    active: bool = True
    """False once set aside: kept, but neither offered nor checked for alerts (R1.4)."""


class _Index(BaseModel):
    leagues: list[League]
    next: int = 2


class LeagueError(ValueError):
    """Why a change to a player's leagues can't be made, said so that Claude can tell the user."""


def is_league_key(user: str) -> bool:
    """Whether `user` is a league's key rather than a player's."""
    return SEPARATOR in user


def player_of(key: str) -> str:
    """The player a league's key belongs to."""
    return key.split(SEPARATOR, 1)[0]


def _first(player: str) -> _Index:
    return _Index(leagues=[League(key=player)])


def _named(index: _Index, name: str) -> League | None:
    wanted = name_key(name)
    return next((league for league in index.leagues if league.name and name_key(league.name) == wanted), None)


def _active(index: _Index) -> int:
    return sum(league.active for league in index.leagues)


def _free(index: _Index, name: str, *, but: League | None = None) -> None:
    if not name_key(name):
        raise LeagueError(f"A league needs a name with a letter or a digit, got {name!r}.")
    taken = _named(index, name)
    if taken is not None and taken is not but:
        raise LeagueError(f"The user already has a league called {taken.name}.")


class LeagueStore:
    def __init__(self, root: Path, files: Files | None = None) -> None:
        self.root = root
        self.files = files or LocalFiles(root)

    def _path(self, player: str) -> str:
        return user_file(player, "-leagues.json")

    def _read(self, player: str) -> _Index:
        text = self.files.read(self._path(player))
        return _first(player) if text is None else _Index.model_validate_json(text)

    def _change(self, player: str, step: Callable[[_Index], League]) -> League:
        done: list[League] = []

        def change(text: str | None) -> str:
            index = _first(player) if text is None else _Index.model_validate_json(text)
            done[:] = [step(index)]
            return index.model_dump_json(indent=2) + "\n"

        update(self.files, self._path(player), change)  # another writer's change kept (mvp-online R3.2)
        return done[0]

    def leagues(self, player: str) -> list[League]:
        """The player's leagues, the first first: one, not named, if they have no index."""
        return self._read(player).leagues

    def find(self, player: str, name: str) -> League | None:
        """The player's league of that name, whatever its case and accents."""
        return _named(self._read(player), name)

    def name(self, player: str, key: str, name: str) -> League:
        """Give the league stored under `key`, not named yet, its name (R1.3)."""

        def step(index: _Index) -> League:
            league = next((league for league in index.leagues if league.key == key), None)
            if league is None:
                raise LeagueError("That league isn't one of the user's.")
            _free(index, name, but=league)
            league.name = name
            return league

        return self._change(player, step)

    def add(self, player: str, name: str) -> League:
        """A new league under the next key; refused while the first has no name, or five are active."""

        def step(index: _Index) -> League:
            _free(index, name)
            if any(league.name is None for league in index.leagues):
                raise LeagueError("The user's league stored so far has no name: name it first.")
            if _active(index) >= MOST_ACTIVE:
                raise LeagueError(f"{MOST_ACTIVE} leagues are active: set one aside first.")
            league = League(key=f"{player}{SEPARATOR}{index.next}", name=name)
            index.leagues.append(league)
            index.next += 1
            return league

        return self._change(player, step)

    def rename_league(self, player: str, name: str, to: str) -> League:
        def step(index: _Index) -> League:
            league = _named(index, name)
            if league is None:
                raise LeagueError(f"The user has no league called {name}.")
            _free(index, to, but=league)
            league.name = to
            return league

        return self._change(player, step)

    def set_aside(self, player: str, name: str) -> League:
        """Kept, but no longer offered or checked; never the player's last active league."""

        def step(index: _Index) -> League:
            league = _named(index, name)
            if league is None:
                raise LeagueError(f"The user has no league called {name}.")
            if league.active and _active(index) == 1:
                raise LeagueError(f"{league.name} is the user's only active league.")
            league.active = False
            return league

        return self._change(player, step)

    def bring_back(self, player: str, name: str) -> League:
        def step(index: _Index) -> League:
            league = _named(index, name)
            if league is None:
                raise LeagueError(f"The user has no league called {name}.")
            if not league.active and _active(index) >= MOST_ACTIVE:
                raise LeagueError(f"{MOST_ACTIVE} leagues are active: set one aside first.")
            league.active = True
            return league

        return self._change(player, step)
