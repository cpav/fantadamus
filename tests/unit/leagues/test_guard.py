"""The guard against replacing a league by accident (mvp-leagues design C3; R2.1 to R2.4): what tells another
league's rules or squad from a change to this one's, and what's stored then."""

from __future__ import annotations

import json
from pathlib import Path

from fantadamus.advice.rules import save_rules
from fantadamus.advice.squad import save_squad
from fantadamus.league.rules import CLASSIC, RulesStore, differences
from fantadamus.league.squads import MINE, SquadStore, shared
from tests.leagues_data import AT, LATER, LINEUP, RULES, rules_with, squad
from tests.memory_files import MemoryFiles


def _rules() -> RulesStore:
    return RulesStore(Path("league"), MemoryFiles())


def _squads() -> SquadStore:
    return SquadStore(Path("league"), MemoryFiles())


def test_differences_name_each_setting_changed() -> None:
    assert differences(RULES, RULES) == []
    assert differences(RULES, rules_with(goal=4.0)) == ["events"]
    lineup = LINEUP.model_copy(update={"bench_size": 12, "thresholds": [60.0, 66.0]})
    assert differences(RULES, RULES.model_copy(update={"lineup": lineup})) == [
        "lineup.thresholds",
        "lineup.bench_size",
    ]


def test_the_same_rules_in_another_order_dont_differ() -> None:
    reordered = RULES.model_copy(update={"events": list(reversed(RULES.events))})
    assert differences(RULES, reordered) == []


def test_filling_in_an_unset_setting_is_no_difference() -> None:
    assert differences(CLASSIC, RULES) == []  # no lineup yet: the setup step fills it in
    partial = RULES.model_copy(update={"lineup": LINEUP.model_copy(update={"bench_size": None})})
    assert differences(partial, RULES) == []


def test_a_first_save_and_the_same_rules_again_are_stored() -> None:
    store = _rules()
    first = save_rules(store, "user-1", RULES, at=AT)
    assert first.status == "stored"
    assert first.priced
    again = save_rules(store, "user-1", RULES, at=LATER)
    stored = store.get("user-1")
    assert again.status == "stored"
    assert stored is not None
    assert stored.saved_at == LATER


def test_rules_that_differ_store_nothing_and_say_what_differs() -> None:
    store = _rules()
    save_rules(store, "user-1", RULES, at=AT)
    asked = save_rules(store, "user-1", rules_with(goal=4.0), at=LATER)
    assert asked.status == "which_league"
    assert asked.differs == ["events"]
    assert asked.saved_at is None
    assert asked.priced is None
    assert "same_league=true" in asked.message
    stored = store.get("user-1")
    assert stored is not None
    assert stored.rules == RULES
    assert stored.saved_at == AT


def test_same_league_stores_the_change_and_keeps_the_rules_it_replaces() -> None:
    store = _rules()
    save_rules(store, "user-1", RULES, at=AT)
    saved = save_rules(store, "user-1", rules_with(goal=4.0), same_league=True, at=LATER)
    stored = store.get("user-1")
    assert saved.status == "stored"
    assert stored is not None
    assert stored.rules == rules_with(goal=4.0)
    assert f"user-1.{AT:%Y%m%dT%H%M%S%fZ}.json" in store.files.list("")


def test_shared_counts_the_new_squads_players_already_stored() -> None:
    store = _squads()
    held = store.set("user-1", MINE, squad(1, 2, 3, 4), at=AT)
    assert shared(held, squad(3, 4, 5, 6, 7)) == 2


def test_a_squad_sharing_under_half_stores_nothing_and_asks() -> None:
    store = _squads()
    store.set("user-1", MINE, squad(1, 2, 3, 4, 5, 6), at=AT)
    asked = save_squad(store, "user-1", MINE, squad(5, 6, 7, 8, 9), same_league=False, at=LATER)
    assert asked.status == "which_league"
    assert "2 of its 5 players" in asked.message
    assert "same_league=true" in asked.message
    held = store.get("user-1")
    assert held is not None
    assert {player.player_id for player in held.players} == {1, 2, 3, 4, 5, 6}


def test_a_transfer_or_same_league_is_stored_and_the_replaced_squad_kept() -> None:
    store = _squads()
    store.set("user-1", MINE, squad(1, 2, 3, 4), at=AT)
    transfer = save_squad(store, "user-1", MINE, squad(1, 2, 3, 9), same_league=False, at=LATER)
    assert transfer.status == "stored"
    kept = store.files.read(f"user-1-squads.{AT:%Y%m%dT%H%M%S%fZ}.json")
    assert kept is not None
    assert [player["player_id"] for player in json.loads(kept)["teams"][MINE]["players"]] == [1, 2, 3, 4]
    rebuilt = save_squad(store, "user-1", MINE, squad(20, 21), same_league=True, at=LATER)
    assert rebuilt.status == "stored"


def test_a_league_mates_squad_is_never_held_back() -> None:
    store = _squads()
    store.set("user-1", "Rivali", squad(1, 2, 3, 4), at=AT)
    assert (
        save_squad(store, "user-1", "Rivali", squad(7, 8, 9), same_league=False, at=LATER).status == "stored"
    )
