"""P3 (mvp-leagues R3.1, R3.3, R3.4): a question is answered for a league only when it names an active one, or
when the player has one active league and names none; never for another league, and never for the nearest
name."""

from __future__ import annotations

from pathlib import Path

from hypothesis import given
from hypothesis import strategies as st

from fantadamus.advice.leagues import Chosen, which
from fantadamus.league.leagues import LeagueStore
from tests.memory_files import MemoryFiles

NAMES = [f"Lega {n}" for n in range(1, 6)]


@given(st.integers(1, 5), st.sets(st.integers(0, 4)), st.one_of(st.none(), st.integers(0, 5)))
def test_p3_an_answer_is_for_the_league_named_or_the_only_one(
    count: int, aside: set[int], named: int | None
) -> None:
    store = LeagueStore(Path("league"), MemoryFiles())
    store.name("user-1", "user-1", NAMES[0])
    for name in NAMES[1:count]:
        store.add("user-1", name)
    for index in sorted(aside):
        if index < count and sum(league.active for league in store.leagues("user-1")) > 1:
            store.set_aside("user-1", NAMES[index])
    leagues = store.leagues("user-1")
    active = [league for league in leagues if league.active]
    asked = None if named is None else ("Lega Altra" if named == 5 else NAMES[named].upper())
    chosen = which(store, "user-1", asked)
    target = None if asked is None else store.find("user-1", asked)
    if asked is None:
        expected = active[0] if len(active) == 1 else None
    else:
        expected = target if target is not None and target.active else None
    if expected is None:
        assert not isinstance(chosen, Chosen)
    else:
        assert chosen == Chosen(expected.key, expected.name, several=len(active) > 1)
