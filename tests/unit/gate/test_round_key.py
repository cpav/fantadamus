"""mvp-gate P3 (R5.1, R5.3): two `a_round` calls share a built round exactly when their options are the same
(design C6)."""

from __future__ import annotations

from typing import Any

from hypothesis import given
from hypothesis import strategies as st

from tests.collect_pages import FcoMatch
from tests.lineup_harness import MATCHES, round_key

options = st.fixed_dictionaries(
    {
        "matches": st.sampled_from([MATCHES, MATCHES[:1], (FcoMatch("Alfa", "Gamma"),)]),
        "players": st.sampled_from(
            [None, [{"name": "Alfa_Nove", "goals": 3}], [{"name": "Alfa_Nove", "goals": 4}]]
        ),
        "league": st.booleans(),
        "squad": st.booleans(),
        "table": st.booleans(),
        "rounds": st.sampled_from([200, 500]),
        "takers": st.sampled_from([None, "<html>a</html>", "<html>b</html>"]),
        "other": st.sampled_from([None, {"https://example.org/x": "one"}, {"https://example.org/x": "two"}]),
        "unavailable": st.sampled_from([None, ("i", "s"), ("i", "t")]),
        "ratings": st.sampled_from([None, "r1", "r2"]),
        "asked": st.booleans(),
    }
)


@given(options, options)
def test_p3_the_same_key_exactly_for_the_same_options(first: dict[str, Any], second: dict[str, Any]) -> None:
    assert (round_key(**first) == round_key(**second)) == (first == second)
