"""Each user's squads, kept privately, by team name (mvp-lineup design C3; R1).

One JSON file per pseudonymous user under the home's `league/` (`lake/home.py`). Team names and rosters are
personal data about league members, so they never reach the repository, fixtures or committed logs."""

from __future__ import annotations

import datetime as dt
import re
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path

from pydantic import BaseModel

from fantadamus.contracts.league import formation_lines
from fantadamus.contracts.types import Role, UtcDatetime
from fantadamus.core.clubs import Clubs, UnknownClubError
from fantadamus.core.names import name_key
from fantadamus.domains.players.resolve import KnownPlayer, resolve_all
from fantadamus.lake.files import Files, LocalFiles, update
from fantadamus.league.rules import user_file

MINE = "mine"
"""The user's own squad; any other name is a league-mate's (R1.5)."""
_WITH_CLUB = re.compile(r"(?P<name>.+?)\s*\((?P<club>[^()]+)\)\s*")


class SquadPlayer(BaseModel):
    player_id: int
    name: str
    """As it was written when the squad was stored."""
    club: str
    role: Role


class StoredSquad(BaseModel):
    team: str
    saved_at: UtcDatetime
    players: list[SquadPlayer]


class _Squads(BaseModel):
    teams: dict[str, StoredSquad] = {}


def _team_key(team: str) -> str:
    key = name_key(team)
    if not key:
        raise ValueError(f"a team needs a name, got {team!r}")
    return key


class SquadStore:
    def __init__(self, root: Path, files: Files | None = None) -> None:
        self.root = root
        self.files = files or LocalFiles(root)

    def _read(self, user: str) -> _Squads:
        text = self.files.read(user_file(user, "-squads.json"))
        return _Squads() if text is None else _Squads.model_validate_json(text)

    def get(self, user: str, team: str = MINE) -> StoredSquad | None:
        return self._read(user).teams.get(_team_key(team))

    def set(self, user: str, team: str, players: Sequence[SquadPlayer], *, at: dt.datetime) -> StoredSquad:
        """Store the team's squad, replacing the one it had; the user's other squads stay. The file an own
        squad replaces is kept under that squad's time."""
        stored = StoredSquad(team=team, saved_at=at, players=list(players))
        key = _team_key(team)

        def change(text: str | None) -> str:
            squads = _Squads() if text is None else _Squads.model_validate_json(text)
            replaced = squads.teams.get(MINE) if key == MINE else None
            if text is not None and replaced is not None:  # kept, as replaced rules are (mvp-leagues R2.3)
                self.files.write(f"{user}-squads.{replaced.saved_at:%Y%m%dT%H%M%S%fZ}.json", text)
            squads.teams[key] = stored
            return squads.model_dump_json(indent=2) + "\n"

        update(self.files, user_file(user, "-squads.json"), change)  # another writer's change kept (R3.2)
        return stored


def shared(stored: StoredSquad, players: Sequence[SquadPlayer]) -> int:
    """How many of `players` the stored squad has (mvp-leagues R2.2)."""
    held = {player.player_id for player in stored.players}
    return sum(player.player_id in held for player in players)


class SquadMatch(BaseModel):
    players: list[KnownPlayer]
    """Everyone, by ID; or nobody, if any name failed (R1.2)."""
    unresolved: dict[str, list[KnownPlayer]]
    """Each name that failed, with the players it could be: none if nobody matched, one if he's listed twice.
    """


def match_squad(names: Iterable[str], known: Sequence[KnownPlayer], clubs: Clubs) -> SquadMatch:
    """The players `names` mean. A name may give its club in brackets: "Rossi (Inter)"."""

    def among(written: str) -> tuple[str, Sequence[KnownPlayer]]:
        given = _WITH_CLUB.fullmatch(written)
        if not given:
            return written, known
        try:
            club = clubs.key(given["club"])
        except UnknownClubError:
            return written, []  # a club no one knows: nobody matches
        return given["name"], [player for player in known if player.club == club]

    resolved = resolve_all(names, among)
    found, unresolved = dict(resolved.found), dict(resolved.unplaced)
    times = Counter(player.player_id for player in found.values())
    unresolved |= {written: [player] for written, player in found.items() if times[player.player_id] > 1}
    players = [] if unresolved else sorted(found.values(), key=lambda player: player.player_id)
    return SquadMatch(players=players, unresolved=unresolved)


def cannot_field(formations: Iterable[str], roles: Mapping[Role, int]) -> list[str]:
    """What the squad can't field: no keeper, or a formation the league allows (R1.3)."""
    warnings = [] if roles.get("P") else ["No keeper: a lineup can't be fielded without one."]
    has = roles.get("D", 0), roles.get("C", 0), roles.get("A", 0)
    for formation in formations:
        lines = formation_lines(formation)
        if any(needed > held for needed, held in zip(lines, has, strict=True)):
            warnings.append(
                f"Can't field {formation}: it needs {lines[0]} defenders, {lines[1]} midfielders and "
                f"{lines[2]} forwards, and the squad has {has[0]}, {has[1]} and {has[2]}."
            )
    return warnings
