"""P1 (mvp-leagues R1.1): for any sequence of saves to two leagues, each one's rules and squad are those of
its own last saves, whatever was saved to the other."""

from __future__ import annotations

from pathlib import Path

from hypothesis import given
from hypothesis import strategies as st

from fantadamus.advice.rules import rules_for
from fantadamus.advice.squad import save_squad
from fantadamus.contracts.league import LeagueRules
from fantadamus.league.leagues import LeagueStore
from fantadamus.league.rules import RulesStore
from fantadamus.league.squads import MINE, SquadStore
from tests.leagues_data import AT, LATER, RULES, rules_with, squad
from tests.memory_files import MemoryFiles

LEAGUES = ("Lega A", "Lega B")
STEPS = st.lists(
    st.tuples(st.sampled_from(LEAGUES), st.sampled_from(("rules", "squad")), st.integers(0, 4)), max_size=12
)


@given(STEPS)
def test_p1_a_leagues_saves_never_change_another(steps: list[tuple[str, str, int]]) -> None:
    files = MemoryFiles()
    leagues = LeagueStore(Path("league"), files)
    rules, squads = RulesStore(Path("league"), files), SquadStore(Path("league"), files)
    last_rules: dict[str, LeagueRules] = {}
    last_squad: dict[str, set[int]] = {}
    for name in LEAGUES:
        assert rules_for(leagues, rules, squads, "user-1", name, RULES, at=AT).status == "stored"
        last_rules[name] = RULES
    for name, what, n in steps:
        found = leagues.find("user-1", name)
        assert found is not None
        if what == "rules":
            changed = rules_with(goal=float(n + 1))
            assert rules_for(leagues, rules, squads, "user-1", name, changed, at=LATER).status == "stored"
            last_rules[name] = changed
        else:
            ids = set(range(n * 10, n * 10 + 5))
            save_squad(squads, found.key, MINE, squad(*ids), same_league=True, at=LATER)
            last_squad[name] = ids
    for name in LEAGUES:
        found = leagues.find("user-1", name)
        assert found is not None
        stored = rules.get(found.key)
        assert stored is not None
        assert stored.rules == last_rules[name]
        held = squads.get(found.key)
        assert ({player.player_id for player in held.players} if held else None) == last_squad.get(name)
