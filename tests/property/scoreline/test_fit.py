"""mvp-scoreline P4 and P6 (R3.3, R3.4): ratings made without noise from any values give those values back; a
fold held out is never fitted on its own round."""

from __future__ import annotations

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st

from fantadamus.domains.recalibration import held_out_fits
from fantadamus.engine.recalibrate import scoreline_fit
from tests.scoreline_rows import starts

value = st.floats(min_value=0.0, max_value=0.6)


@given(value, value, value, st.integers(2, 6), st.integers(3, 9))
def test_p4_known_values_come_back(
    conceded: float, scored: float, beta: float, players: int, rounds: int
) -> None:
    values = {"P": (beta, 0.0), "D": (conceded, scored), "C": (scored, conceded), "A": (conceded / 2, scored)}
    fit = scoreline_fit(starts(range(1, rounds + 1), players, noisy=False, values=values))
    found = {slope.name: slope.value for slope in fit.slopes}
    assume(len(found) == 7)  # a design with no spread within players can't be fitted, and says so
    assert found["CONCEDED_VOTE_D"] == pytest.approx(conceded, abs=1e-6)
    assert found["SCORED_VOTE_D"] == pytest.approx(scored, abs=1e-6)
    assert found["KEEPER_BETA"] == pytest.approx(beta, abs=1e-6)


@given(st.integers(2, 6), st.floats(min_value=-2.0, max_value=2.0))
def test_p6_never_fitted_on_what_it_scores(rounds: int, shift: float) -> None:
    """Moving every rating of the round held out moves nothing in the values its fold was fitted with."""
    rows = starts(range(1, rounds + 1), 4)
    moved = [row.model_copy(update={"rating": row.rating + shift}) if row.round == 1 else row for row in rows]
    assert held_out_fits(rows)[1] == held_out_fits(moved)[1]
