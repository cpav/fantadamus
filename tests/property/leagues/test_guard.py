"""P2 (mvp-leagues R2.1, R2.2): rules that differ, or an own squad sharing under half its players, saved
without `same_league`, never replace what's stored."""

from __future__ import annotations

from pathlib import Path

from hypothesis import given
from hypothesis import strategies as st

from fantadamus.advice.rules import save_rules
from fantadamus.advice.squad import save_squad
from fantadamus.league.rules import RulesStore, differences
from fantadamus.league.squads import MINE, SquadStore
from tests.leagues_data import AT, LATER, RULES, rules_with, squad
from tests.memory_files import MemoryFiles

SIGN = {row.event: 1.0 if row.points >= 0 else -1.0 for row in RULES.events}
CHANGES = st.dictionaries(
    st.sampled_from(sorted(SIGN)), st.sampled_from([0.5, 1.0, 2.0, 3.0, 4.0]), max_size=3
).map(lambda points: {event: SIGN[event] * value for event, value in points.items()})
IDS = st.sets(st.integers(1, 40), min_size=1, max_size=25)


@given(CHANGES, CHANGES)
def test_p2_rules_that_differ_never_replace_the_stored_ones(
    first: dict[str, float], second: dict[str, float]
) -> None:
    store = RulesStore(Path("league"), MemoryFiles())
    held, given_rules = rules_with(**first), rules_with(**second)
    save_rules(store, "user-1", held, at=AT)
    result = save_rules(store, "user-1", given_rules, at=LATER)
    stored = store.get("user-1")
    assert stored is not None
    if differences(held, given_rules):
        assert result.status == "which_league"
        assert stored.rules == held
    else:
        assert result.status == "stored"
        assert stored.saved_at == LATER


@given(IDS, IDS)
def test_p2_a_squad_sharing_under_half_never_replaces_the_stored_one(held: set[int], new: set[int]) -> None:
    store = SquadStore(Path("league"), MemoryFiles())
    store.set("user-1", MINE, squad(*held), at=AT)
    result = save_squad(store, "user-1", MINE, squad(*new), same_league=False, at=LATER)
    stored = store.get("user-1")
    assert stored is not None
    now = {player.player_id for player in stored.players}
    if 2 * len(held & new) < len(new):
        assert result.status == "which_league"
        assert now == held
    else:
        assert result.status == "stored"
        assert now == new
