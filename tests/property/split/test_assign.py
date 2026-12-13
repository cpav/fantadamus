"""mvp-split-ci P1 and P2 (R1.2, R1.3; design C1): `assign` puts every unit in exactly one half, whatever
order they come in, and the halves differ by at most the largest unit."""

from __future__ import annotations

from random import Random

from hypothesis import given
from hypothesis import strategies as st
from scripts.checks import shards

UNITS = st.dictionaries(
    st.text(alphabet="abcdefgh/._", min_size=1, max_size=12),
    st.floats(min_value=0, max_value=10_000, allow_nan=False, allow_infinity=False),
    max_size=40,
)
HALVES = st.integers(min_value=1, max_value=4)


@given(UNITS, HALVES)
def test_p1_every_unit_in_exactly_one_half(units: dict[str, float], count: int) -> None:
    halves = shards.assign(units, count)
    assert len(halves) == count
    assert sorted(name for half in halves for name in half) == sorted(units)


@given(UNITS, HALVES, st.randoms(use_true_random=False))
def test_p1_the_order_does_not_matter(units: dict[str, float], count: int, random: Random) -> None:
    items = list(units.items())
    random.shuffle(items)
    assert shards.assign(dict(items), count) == shards.assign(units, count)


@given(UNITS, HALVES)
def test_p2_the_halves_differ_by_at_most_the_largest_unit(units: dict[str, float], count: int) -> None:
    sums = [sum(units[name] for name in half) for half in shards.assign(units, count)]
    largest = max(units.values(), default=0.0)
    assert max(sums) - min(sums) <= largest + 1e-9 * (1 + sum(units.values()))
