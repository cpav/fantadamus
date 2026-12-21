"""Which league a question or a save is for (mvp-leagues design C2, C3; R1.3, R2.1, R2.2, R3.2 to R3.4)."""

from __future__ import annotations

from pathlib import Path

from fantadamus.advice.leagues import Chosen, NotChosen, for_saving, which
from fantadamus.league.leagues import LeagueStore
from fantadamus.league.rules import RulesStore
from fantadamus.league.squads import MINE, SquadStore
from tests.leagues_data import AT, RULES, squad
from tests.memory_files import MemoryFiles


def _stores() -> tuple[LeagueStore, RulesStore, SquadStore]:
    files = MemoryFiles()
    return (
        LeagueStore(Path("league"), files),
        RulesStore(Path("league"), files),
        SquadStore(Path("league"), files),
    )


def _two() -> tuple[LeagueStore, RulesStore, SquadStore]:
    leagues, rules, squads = _stores()
    leagues.name("user-1", "user-1", "Lega Uno")
    leagues.add("user-1", "Lega Due")
    return leagues, rules, squads


def test_one_league_is_chosen_without_asking() -> None:
    leagues, _, _ = _stores()
    assert which(leagues, "user-1", None) == Chosen("user-1", None, several=False)


def test_several_leagues_and_none_named_ask_which() -> None:
    leagues, _, _ = _two()
    asked = which(leagues, "user-1", None)
    assert isinstance(asked, NotChosen)
    assert asked.status == "league"
    assert asked.leagues == ["Lega Uno", "Lega Due"]
    assert "Lega Uno or Lega Due" in asked.message


def test_a_named_league_is_chosen_and_named_in_answers() -> None:
    leagues, _, _ = _two()
    chosen = which(leagues, "user-1", "lega due")
    assert chosen == Chosen("user-1--2", "Lega Due", several=True)
    assert isinstance(chosen, Chosen)
    assert chosen.named == "Lega Due"


def test_an_unknown_or_set_aside_league_is_refused_never_guessed() -> None:
    leagues, _, _ = _two()
    unknown = which(leagues, "user-1", "Lega Tre")
    assert isinstance(unknown, NotChosen)
    assert "no league called Lega Tre" in unknown.message
    leagues.set_aside("user-1", "Lega Due")
    aside = which(leagues, "user-1", "Lega Due")
    assert isinstance(aside, NotChosen)
    assert "set aside" in aside.message
    assert which(leagues, "user-1", None) == Chosen("user-1", "Lega Uno", several=False)


def test_a_name_for_an_unnamed_only_league_says_how_to_name_it() -> None:
    leagues, _, _ = _stores()
    asked = which(leagues, "user-1", "Lega Uno")
    assert isinstance(asked, NotChosen)
    assert "leagues(to='Lega Uno')" in asked.message


def test_saving_to_a_new_name_names_an_empty_first_league() -> None:
    leagues, rules, squads = _stores()
    chosen = for_saving(leagues, rules, squads, "user-1", "Lega Uno", may_add=True)
    assert chosen == Chosen("user-1", "Lega Uno", several=False)


def test_saving_to_a_new_name_asks_to_name_a_first_league_in_use() -> None:
    leagues, rules, squads = _stores()
    rules.set("user-1", RULES, at=AT)
    asked = for_saving(leagues, rules, squads, "user-1", "Lega Due", may_add=True)
    assert isinstance(asked, NotChosen)
    assert asked.status == "name_first"
    assert leagues.find("user-1", "Lega Due") is None


def test_only_rules_start_a_league() -> None:
    leagues, rules, squads = _two()
    squads.set("user-1", MINE, squad(1, 2), at=AT)
    refused = for_saving(leagues, rules, squads, "user-1", "Lega 2", may_add=False)
    assert isinstance(refused, NotChosen)
    assert "no league called Lega 2" in refused.message
    added = for_saving(leagues, rules, squads, "user-1", "Lega Tre", may_add=True)
    assert added == Chosen("user-1--3", "Lega Tre", several=True)


def test_a_sixth_league_is_refused_with_the_reason() -> None:
    leagues, rules, squads = _two()
    for n in (3, 4, 5):
        leagues.add("user-1", f"Lega {n}")
    refused = for_saving(leagues, rules, squads, "user-1", "Lega 6", may_add=True)
    assert isinstance(refused, NotChosen)
    assert refused.status == "refused"
    assert "5 leagues are active" in refused.message
