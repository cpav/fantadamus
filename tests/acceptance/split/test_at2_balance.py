"""mvp-split-ci AT-2 (R1.3, R1.5; design C1, C2): the committed times list shares the suite out evenly, and
the number of halves is set in one place."""

from __future__ import annotations

import re

import pytest
from scripts.checks import shards


def test_at2_the_committed_times_balance() -> None:
    times = shards.load()
    assert len(times.seconds) > 300, "refresh it with `make shard-times`"
    assert times.budget <= set(times.seconds)
    units = shards.unit_seconds(times.seconds, times.budget, times.seconds)
    sums = [sum(units[unit] for unit in half) for half in shards.assign(units, shards.SHARDS)]
    assert max(sums) - min(sums) <= 0.10 * max(sums), sums


def test_at2_the_number_of_halves_is_set_once() -> None:
    assert shards.SHARDS >= 2
    with pytest.raises(ValueError, match=re.escape("SHARDS in scripts/checks/shards.py")):
        shards.parse_shard(f"1/{shards.SHARDS + 1}")
