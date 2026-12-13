"""The suite in halves, by test file, on measured times (mvp-split-ci design C1 and C2).

CI runs the tests in `SHARDS` jobs at once; `pytest --shard i/n` (`tests/shard_plugin.py`) keeps half `i`. A
unit is a test file, except that every file holding a budget test belongs to one unit, `budget`, so that the
timing process (mvp-store C7) starts in one half only. Units are shared out longest first, each to the half
with the least so far. The times are `tests/shard_times.json`, written by `make shard-times` from a run timed
as `make check` times it.

Usage: python -m scripts.checks.shards measure"""

from __future__ import annotations

import json
import os
import re
import statistics
import subprocess
import sys
import tempfile
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TIMES = ROOT / "tests" / "shard_times.json"
SHARDS = 2
"""How many parts CI splits the tests into: the one place the number is set (R1.3)."""
BUDGET = "budget"
"""The unit every file with a budget test belongs to."""
BALANCE_TEST = "tests/acceptance/split/test_at2_balance.py::test_at2_the_committed_times_balance"
_SHARD = re.compile(r"(?P<index>\d+)/(?P<count>\d+)")

Runner = Callable[[Sequence[str], dict[str, str]], subprocess.CompletedProcess[str]]


@dataclass(frozen=True)
class Times:
    """Each test file's summed seconds, and the files that hold a budget test."""

    seconds: dict[str, float]
    budget: frozenset[str]


def load(path: Path = TIMES) -> Times:
    if not path.exists():
        return Times({}, frozenset())
    data = json.loads(path.read_text(encoding="utf-8"))
    return Times(
        {str(name): float(value) for name, value in data["seconds"].items()}, frozenset(data["budget"])
    )


def dump(times: Times, path: Path = TIMES) -> None:
    data = {
        "budget": sorted(times.budget),
        "seconds": {name: round(times.seconds[name], 1) for name in sorted(times.seconds)},
    }
    path.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")


def unit_seconds(
    files: Iterable[str], budget: Iterable[str], seconds: Mapping[str, float]
) -> dict[str, float]:
    """Each unit's time. A file missing from the list, a new one, counts the listed files' median (R1.2)."""
    missing = statistics.median(seconds.values()) if seconds else 1.0
    budget_files = set(budget)
    units: dict[str, float] = {}
    for name in files:
        unit = BUDGET if name in budget_files else name
        units[unit] = units.get(unit, 0.0) + seconds.get(name, missing)
    return units


def assign(units: Mapping[str, float], shards: int) -> list[frozenset[str]]:
    """Longest first, ties by name, each unit to the half with the least so far, ties to the lower number."""
    if shards < 1:
        raise ValueError("the suite needs at least one part")
    halves: list[set[str]] = [set() for _ in range(shards)]
    sums = [0.0] * shards
    for name, seconds in sorted(units.items(), key=lambda unit: (-unit[1], unit[0])):
        least = min(range(shards), key=lambda index: (sums[index], index))
        halves[least].add(name)
        sums[least] += seconds
    return [frozenset(half) for half in halves]


def parse_shard(value: str, shards: int = SHARDS) -> tuple[int, int]:
    """`i/n` as two numbers. Any other `n` than `SHARDS` is refused, so a stale command can't run a third and
    pass."""
    match = _SHARD.fullmatch(value.strip())
    if match is None:
        raise ValueError("write it as I/N, for example 1/2")
    index, count = int(match["index"]), int(match["count"])
    if count != shards:
        raise ValueError(f"the suite is split in {shards} (SHARDS in scripts/checks/shards.py), not {count}")
    if not 1 <= index <= count:
        raise ValueError(f"{index} isn't one of 1 to {count}")
    return index, count


def measure(run: Runner | None = None, path: Path = TIMES) -> int:
    """Run the tests as `make check` runs them, timing each file, and write the list only if they all pass."""
    from scripts.checks import run_all  # here, not above: run_all reads SHARDS from this module

    with tempfile.TemporaryDirectory() as folder:
        recorded = Path(folder) / "shard_times.json"
        command = (
            *run_all.TESTS[0].command,
            "-p",
            "no:cacheprovider",
            f"--deselect={BALANCE_TEST}",  # it checks the list this run writes
            f"--record-shard-times={recorded}",
        )
        env = {**run_all.check_env(os.environ), **dict(run_all.TESTS[0].env)}
        completed = (run or run_all._run)(command, env)
        if completed.returncode != 0 or not recorded.exists():
            print("make shard-times: the tests failed, so the list is unchanged", file=sys.stderr)
            return 1
        dump(load(recorded), path)
    print(f"make shard-times: wrote {path.relative_to(ROOT) if path.is_relative_to(ROOT) else path}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args != ["measure"]:
        print("usage: python -m scripts.checks.shards measure", file=sys.stderr)
        return 2
    return measure()


if __name__ == "__main__":
    raise SystemExit(main())
