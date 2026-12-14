"""Name resolution (design C4; R1.2, R1.3).

Names match ignoring case, accents, spacing and punctuation. A name resolves to a player when it equals his
name, or when one name's words all appear in the other's: "Rossi" finds "Marco Rossi" if no other Rossi is
known, and "Giorgio Bianchi" finds a profile written "Bianchi". A single letter is an initial, so "Rossi M."
and "Marco R." both find "Marco Rossi". But an initial never stands in for a whole name: of the two names,
the one with fewer whole words must have each of them in the other. So an outlet's "SKORUPSKI L" finds
Skorupski and not Libra, whom the initial would pair with once every listed player is known (mvp-roles task
2.2). The two sites' spellings meet too: a hyphen splits a name ("MILINKOVIC V" finds "Milinkovic-Savic V."),
and whole words may run together ("DEL PRATO E" finds "Delprato"). More than one match gives the candidates
instead of a guess.
"""

from __future__ import annotations

import functools
import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field

from pydantic import BaseModel, ConfigDict

from fantadamus.core.names import name_key


class KnownPlayer(BaseModel):
    """A player the lake has season figures for."""

    model_config = ConfigDict(frozen=True)

    player_id: int
    name: str
    club: str


class Resolution(BaseModel):
    player: KnownPlayer | None
    """The player, when exactly one matches."""
    candidates: list[KnownPlayer]
    """Every match when more than one does; empty when exactly one or none does."""


_SEPARATORS = re.compile(r"[\s\-]+")


@functools.cache
def _words(name: str) -> tuple[str, ...]:
    return tuple(key for key in map(name_key, _SEPARATORS.split(name)) if key)


def _whole(words: Sequence[str]) -> list[str]:
    return [word for word in words if len(word) > 1]


@functools.cache
def _spellings(name: str) -> tuple[tuple[str, ...], ...]:
    """The name's words as written, and with the whole words run together: "Del Prato" is also "Delprato". A
    squad's names are matched thousands of times per answer, so each is worked out once (mvp-lineup C4)."""
    words = _words(name)
    whole = _whole(words)
    if len(whole) < 2:
        return (words,)
    return (words, ("".join(whole), *(word for word in words if len(word) == 1)))


def _pairs(a: str, b: str) -> bool:
    """A word pairs with the same word or with its initial."""
    return a == b or ((len(a) == 1) != (len(b) == 1) and a[0] == b[0])


def _covers(small: Sequence[str], large: Sequence[str]) -> bool:
    """Every word of `small` pairs with its own word of `large`, whole words first."""
    free = list(large)
    for word in sorted(small, key=len, reverse=True):
        partner = next((other for other in free if other == word), None)
        partner = partner or next((other for other in free if _pairs(word, other)), None)
        if partner is None:
            return False
        free.remove(partner)
    return True


def _whole_words(a: Sequence[str], b: Sequence[str]) -> bool:
    """The name with fewer whole words (more than one letter) has each of them in the other."""
    small, large = sorted((_whole(a), _whole(b)), key=len)
    free = list(large)
    for word in small:
        if word not in free:
            return False
        free.remove(word)
    return True


def _match(a: Sequence[str], b: Sequence[str]) -> bool:
    return _whole_words(a, b) and (_covers(a, b) or _covers(b, a))


def resolve(name: str, players: Iterable[KnownPlayer]) -> Resolution:
    """The player `name` refers to, or the candidates when it could be more than one."""
    words = _words(name)
    known = sorted(set(players), key=lambda player: player.player_id)
    exact = [player for player in known if words and name_key(player.name) == name_key(name)]
    matches = exact or [
        player
        for player in known
        if words
        and any(_match(ours, theirs) for ours in _spellings(name) for theirs in _spellings(player.name))
    ]
    if len(matches) == 1:
        return Resolution(player=matches[0], candidates=[])
    return Resolution(player=None, candidates=matches)


def same_surname(name: str, mates: Iterable[KnownPlayer]) -> KnownPlayer | None:
    """The one club-mate whose whole words include `name`'s, initials aside: a last resort among club-mates,
    for a name `resolve` can't place. An outlet's "ANGUISSA A" is "Zambo Anguissa", and its "ROMERO J" the
    club's one "Romero D." (mvp-roles task 5.2). It could be someone else, so an answer says so."""
    ours = _whole(_words(name))
    found = [mate for mate in mates if ours and all(word in _whole(_words(mate.name)) for word in ours)]
    return found[0] if len(found) == 1 else None


def named(name: str, mates: Sequence[KnownPlayer]) -> KnownPlayer | None:
    """The club-mate `name` means: by his name, or else by his surname (mvp-app R7.1)."""
    return resolve(name, mates).player or same_surname(name, mates)


def named_rows[R](
    player: KnownPlayer,
    rows: Sequence[R],
    name_of: Callable[[R], str],
    mates: Sequence[KnownPlayer],
    who: Callable[[str], KnownPlayer | None] | None = None,
) -> tuple[list[R], bool]:
    """The rows about `player`, and whether they were found by surname: the rows that name him, or else, when
    none does, the rows whose surname is his alone (mvp-app R7.1). Row by row, one outlet writing his whole
    name and another his surname alone would count both; here the whole name wins. `who` resolves one name,
    for a caller that keeps what it found."""
    placed = who or (lambda name: resolve(name, mates).player)
    found = [row for row in rows if placed(name_of(row)) == player]
    if found:
        return found, False
    return [row for row in rows if same_surname(name_of(row), mates) == player], True


@dataclass
class Resolved:
    """A list of names among some players (mvp-app R7.1)."""

    found: list[tuple[str, KnownPlayer]] = field(default_factory=list)
    """Each name placed, in order, with its player."""
    unplaced: dict[str, list[KnownPlayer]] = field(default_factory=dict)
    """Each name not placed, in order, with the players it could be: none if nobody matched."""

    @property
    def unknown(self) -> list[str]:
        """The names that match nobody, in order."""
        return [name for name, could_be in self.unplaced.items() if not could_be]

    @property
    def choose(self) -> dict[str, list[KnownPlayer]]:
        """The names that could be more than one player, in order."""
        return {name: could_be for name, could_be in self.unplaced.items() if could_be}


def resolve_all(
    names: Iterable[str],
    among: Sequence[KnownPlayer] | Callable[[str], tuple[str, Sequence[KnownPlayer]]],
) -> Resolved:
    """Each name among the players, or among those `among` gives for it with the name to look for (a squad's
    "Rossi (Inter)" is "Rossi" among Inter's players)."""
    resolved = Resolved()
    for written in names:
        name, players = among(written) if callable(among) else (written, among)
        resolution = resolve(name, players)
        if resolution.player is not None:
            resolved.found.append((written, resolution.player))
        else:
            resolved.unplaced[written] = resolution.candidates
    return resolved
