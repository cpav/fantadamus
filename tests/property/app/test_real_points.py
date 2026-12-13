"""mvp-app P4 (R6.2; design C6): for any values and counts, `real_points` is the sum of value times count over
the events it can count, and names exactly those with a value and no count."""

from __future__ import annotations

import math

from hypothesis import given
from hypothesis import strategies as st

from fantadamus.engine.points import real_points

EVENTS = st.sampled_from(["goal", "assist", "yellow_card", "red_card", "own_goal", "clean_sheet"])
VALUES = st.dictionaries(EVENTS, st.floats(min_value=-5, max_value=5, allow_nan=False))
COUNTS = st.dictionaries(EVENTS, st.none() | st.integers(min_value=0, max_value=4).map(float))


@given(VALUES, COUNTS)
def test_p4_real_points_sums_what_it_can_count(
    values: dict[str, float], counts: dict[str, float | None]
) -> None:
    points, missing = real_points(values, counts)
    counted = [value * (counts.get(event) or 0.0) for event, value in values.items() if event in counts]
    assert math.isclose(points, math.fsum(counted), abs_tol=1e-9)
    unknown = {event for event, count in counts.items() if count is None}
    assert missing == {event for event, value in values.items() if value and event in unknown}
