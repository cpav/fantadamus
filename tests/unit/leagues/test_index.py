"""A player's leagues: keys, names, at most five active, rename, set aside, bring back (mvp-leagues design C1;
R1.1, R1.2, R1.4, R1.5, R5.1)."""

from __future__ import annotations

from pathlib import Path

import pytest

from fantadamus.league.leagues import (
    MOST_ACTIVE,
    League,
    LeagueError,
    LeagueStore,
    is_league_key,
    player_of,
)
from tests.memory_files import MemoryFiles


def _store() -> LeagueStore:
    return LeagueStore(Path("league"), MemoryFiles())


def test_a_player_without_an_index_has_one_league_under_their_key() -> None:
    store = _store()
    assert store.leagues("user-1") == [League(key="user-1")]
    assert store.files.list("") == []  # reading writes nothing


def test_the_first_league_keeps_the_players_key_and_others_get_their_own() -> None:
    store = _store()
    first = store.name("user-1", "user-1", "Lega Uno")
    second = store.add("user-1", "Lega Due")
    third = store.add("user-1", "Lega Tre")
    assert (first.key, second.key, third.key) == ("user-1", "user-1--2", "user-1--3")
    assert [league.name for league in store.leagues("user-1")] == ["Lega Uno", "Lega Due", "Lega Tre"]
    assert is_league_key(second.key)
    assert not is_league_key("user-1")
    assert player_of(second.key) == "user-1"


def test_names_match_whatever_their_case_and_accents() -> None:
    store = _store()
    store.name("user-1", "user-1", "Lega Città")
    found = store.find("user-1", "LEGA CITTA")
    assert found is not None
    assert found.key == "user-1"
    with pytest.raises(LeagueError, match="already has a league called Lega Città"):
        store.add("user-1", "lega citta")


def test_two_players_may_use_the_same_name() -> None:
    store = _store()
    store.name("user-1", "user-1", "Amici")
    store.name("user-2", "user-2", "Amici")
    found = store.find("user-2", "Amici")
    assert found is not None
    assert found.key == "user-2"


def test_a_second_league_needs_the_first_named() -> None:
    with pytest.raises(LeagueError, match="no name"):
        _store().add("user-1", "Lega Due")


def test_at_most_five_are_active() -> None:
    store = _store()
    store.name("user-1", "user-1", "Lega 1")
    for n in range(2, MOST_ACTIVE + 1):
        store.add("user-1", f"Lega {n}")
    with pytest.raises(LeagueError, match="5 leagues are active"):
        store.add("user-1", "Lega 6")
    store.set_aside("user-1", "Lega 2")
    sixth = store.add("user-1", "Lega 6")
    assert sixth.key == "user-1--6"  # a key is never used twice
    with pytest.raises(LeagueError, match="5 leagues are active"):
        store.bring_back("user-1", "Lega 2")


def test_rename_set_aside_and_bring_back_keep_the_key() -> None:
    store = _store()
    store.name("user-1", "user-1", "Lega Uno")
    store.add("user-1", "Lega Due")
    assert store.rename_league("user-1", "lega due", "Serie B").key == "user-1--2"
    assert not store.set_aside("user-1", "Serie B").active
    assert store.bring_back("user-1", "Serie B").active
    with pytest.raises(LeagueError, match="already has a league called Lega Uno"):
        store.rename_league("user-1", "Serie B", "Lega Uno")


def test_the_last_active_league_isnt_set_aside() -> None:
    store = _store()
    store.name("user-1", "user-1", "Lega Uno")
    with pytest.raises(LeagueError, match="only active league"):
        store.set_aside("user-1", "Lega Uno")


def test_an_unknown_league_is_refused_by_name() -> None:
    store = _store()
    with pytest.raises(LeagueError, match="no league called Altro"):
        store.rename_league("user-1", "Altro", "Nuovo")
