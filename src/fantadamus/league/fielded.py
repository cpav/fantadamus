"""What each user really fielded in a round, kept privately beside their squads (mvp-review design C4; R1).

One JSON file per pseudonymous user under the home's `league/` (`lake/home.py`). A fielded lineup says what a
named team did, so it never reaches the repository, fixtures or committed logs."""

from __future__ import annotations

import datetime as dt
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

from pydantic import BaseModel

from fantadamus.contracts.league import LineupRules
from fantadamus.contracts.types import UtcDatetime
from fantadamus.core.names import name_key
from fantadamus.domains.players.resolve import KnownPlayer, resolve_all
from fantadamus.domains.review import Advice, Picked, formation_of
from fantadamus.lake.files import Files, LocalFiles, update
from fantadamus.league.rules import user_file
from fantadamus.league.squads import StoredSquad

ELEVEN = 11


class FieldedLineup(BaseModel):
    round: int
    team: str
    formation: str
    starters: list[int]
    bench: list[int]
    """In the order the user put it."""
    captain: int | None = None
    vice: int | None = None
    as_advised: bool = False
    saved_at: UtcDatetime

    def picked(self) -> Picked:
        return Picked(self.formation, tuple(self.starters), tuple(self.bench), self.captain, self.vice)


class Refused(BaseModel):
    reason: str


class Choose(BaseModel):
    unresolved: dict[str, list[KnownPlayer]]
    """Each name that could be more than one player of the squad, with who it could be."""


class _Fielded(BaseModel):
    lineups: dict[str, FieldedLineup] = {}


def _key(team: str, round: int) -> str:
    return f"{name_key(team)}:{round}"


class FieldedStore:
    def __init__(self, root: Path, files: Files | None = None) -> None:
        self.root = root
        self.files = files or LocalFiles(root)

    def _read(self, user: str) -> _Fielded:
        text = self.files.read(user_file(user, "-fielded.json"))
        return _Fielded() if text is None else _Fielded.model_validate_json(text)

    def get(self, user: str, team: str, round: int) -> FieldedLineup | None:
        return self._read(user).lineups.get(_key(team, round))

    def set(self, user: str, lineup: FieldedLineup) -> FieldedLineup:
        """Store it, replacing what the user said before for the same team and round."""

        def change(text: str | None) -> str:
            fielded = _Fielded() if text is None else _Fielded.model_validate_json(text)
            fielded.lineups[_key(lineup.team, lineup.round)] = lineup
            return fielded.model_dump_json(indent=2) + "\n"

        update(self.files, user_file(user, "-fielded.json"), change)  # another writer's change kept (R3.2)
        return lineup


def as_advised(advice: Advice, *, round: int, team: str, at: dt.datetime) -> FieldedLineup:
    """What the user fielded when they followed the advice (R1.2)."""
    return FieldedLineup(
        round=round,
        team=team,
        formation=advice.formation,
        starters=advice.starters,
        bench=advice.bench,
        captain=advice.captain,
        vice=advice.vice,
        as_advised=True,
        saved_at=at,
    )


def fielded_lineup(
    squad: StoredSquad,
    rules: LineupRules,
    *,
    round: int,
    starters: Sequence[str],
    bench: Sequence[str],
    captain: str | None,
    vice: str | None,
    at: dt.datetime,
) -> FieldedLineup | Refused | Choose:
    """The lineup the names mean, as the league could have fielded it (R1.1, R1.3)."""
    known = [
        KnownPlayer(player_id=player.player_id, name=player.name, club=player.club)
        for player in squad.players
    ]
    resolved = resolve_all(
        dict.fromkeys([*starters, *bench, *(choice for choice in (captain, vice) if choice)]), known
    )
    if resolved.unknown:
        return Refused(reason=f"{resolved.unknown[0]} isn't in this squad")
    if resolved.unplaced:
        return Choose(unresolved=resolved.unplaced)
    found = {name: player.player_id for name, player in resolved.found}
    eleven, kept = [found[name] for name in starters], [found[name] for name in bench]
    problem = _cant_field(squad, rules, eleven, kept)
    if problem is not None:
        return Refused(reason=problem)
    roles = {player.player_id: player.role for player in squad.players}
    wearing, covering = (found[choice] if choice else None for choice in (captain, vice))
    for who, player in (("the captain", wearing), ("the vice", covering)):
        if player is not None and player not in eleven:
            return Refused(reason=f"{who} must start")
    if wearing is not None and wearing == covering:
        return Refused(reason="the vice can't be the captain")
    return FieldedLineup(
        round=round,
        team=squad.team,
        formation=formation_of(roles, eleven),
        starters=eleven,
        bench=kept,
        captain=wearing,
        vice=covering,
        saved_at=at,
    )


def _cant_field(squad: StoredSquad, rules: LineupRules, eleven: list[int], bench: list[int]) -> str | None:
    """Why the league couldn't field this, or None if it could."""
    names = {player.player_id: player.name for player in squad.players}
    twice = [player for player, times in Counter([*eleven, *bench]).items() if times > 1]
    if twice:
        return f"{names[twice[0]]} is listed twice"
    if len(eleven) != ELEVEN:
        return f"an eleven needs {ELEVEN} players: got {len(eleven)}"
    roles = {player.player_id: player.role for player in squad.players}
    keepers = sum(roles[player] == "P" for player in eleven)
    if keepers != 1:
        return f"an eleven needs one keeper: got {keepers}"
    formation = formation_of(roles, eleven)
    if rules.formations is not None and formation not in rules.formations:
        return f"{formation} isn't a formation this league allows: {', '.join(rules.formations)}"
    if rules.bench_size is not None and len(bench) > rules.bench_size:
        return f"a bench of {len(bench)} places, and this league's has {rules.bench_size}"
    return None
