"""mvp-split-ci task 1 (R1.2 to R1.5, design C1 and C2): the units, the times list, `--shard` and `make
shard-times`, as pure functions."""

from __future__ import annotations

import json
import re
import subprocess
from collections.abc import Sequence
from pathlib import Path

import pytest
from scripts.checks import shards


def test_the_budget_files_are_one_unit() -> None:
    units = shards.unit_seconds(
        ["a.py", "b.py", "c.py"], {"b.py", "c.py"}, {"a.py": 3.0, "b.py": 1.0, "c.py": 2.0}
    )
    assert units == {"a.py": 3.0, shards.BUDGET: 3.0}


def test_a_file_missing_from_the_list_counts_the_median() -> None:
    units = shards.unit_seconds(["a.py", "new.py"], set(), {"a.py": 1.0, "b.py": 5.0, "c.py": 9.0})
    assert units == {"a.py": 1.0, "new.py": 5.0}


def test_an_empty_list_counts_a_second_a_file() -> None:
    assert shards.unit_seconds(["a.py", "b.py"], {"b.py"}, {}) == {"a.py": 1.0, shards.BUDGET: 1.0}


def test_a_listed_file_that_is_gone_is_ignored() -> None:
    assert shards.unit_seconds(["a.py"], {"gone.py"}, {"a.py": 2.0, "gone.py": 50.0}) == {"a.py": 2.0}


def test_assign_shares_out_longest_first() -> None:
    halves = shards.assign({"a": 5.0, "b": 4.0, "c": 3.0, "d": 2.0}, 2)
    assert halves == [frozenset({"a", "d"}), frozenset({"b", "c"})]


def test_assign_needs_at_least_one_half() -> None:
    with pytest.raises(ValueError, match="at least one"):
        shards.assign({"a": 1.0}, 0)


@pytest.mark.parametrize(("value", "expected"), [("1/2", (1, 2)), ("2/2", (2, 2))])
def test_a_shard_is_written_i_of_n(value: str, expected: tuple[int, int]) -> None:
    assert shards.parse_shard(value, 2) == expected


@pytest.mark.parametrize(
    ("value", "message"),
    [
        ("half", "write it as I/N"),
        ("1-2", "write it as I/N"),
        ("0/2", "0 isn't one of 1 to 2"),
        ("3/2", "3 isn't one of 1 to 2"),
        ("1/3", "split in 2 (SHARDS in scripts/checks/shards.py), not 3"),
    ],
)
def test_a_wrong_shard_says_why(value: str, message: str) -> None:
    with pytest.raises(ValueError, match=re.escape(message)):
        shards.parse_shard(value, 2)


def test_the_list_keeps_its_times_and_budget_files(tmp_path: Path) -> None:
    path = tmp_path / "times.json"
    shards.dump(shards.Times({"b.py": 2.345, "a.py": 1.0}, frozenset({"b.py"})), path)
    assert shards.load(path) == shards.Times({"a.py": 1.0, "b.py": 2.3}, frozenset({"b.py"}))
    assert list(json.loads(path.read_text(encoding="utf-8"))["seconds"]) == ["a.py", "b.py"]


def test_a_missing_list_is_empty(tmp_path: Path) -> None:
    assert shards.load(tmp_path / "none.json") == shards.Times({}, frozenset())


def _runner(code: int, writes: bool) -> tuple[list[Sequence[str]], shards.Runner]:
    calls: list[Sequence[str]] = []

    def run(command: Sequence[str], env: dict[str, str]) -> subprocess.CompletedProcess[str]:
        calls.append(command)
        assert env["HYPOTHESIS_PROFILE"] == "ci"  # timed as `make check` runs the tests
        if writes:
            out = next(arg.split("=", 1)[1] for arg in command if arg.startswith("--record-shard-times="))
            shards.dump(shards.Times({"a.py": 1.0}, frozenset()), Path(out))
        return subprocess.CompletedProcess(list(command), code)

    return calls, run


def test_measure_writes_the_list_when_the_tests_pass(tmp_path: Path) -> None:
    calls, run = _runner(0, writes=True)
    assert shards.measure(run, tmp_path / "times.json") == 0
    assert shards.load(tmp_path / "times.json").seconds == {"a.py": 1.0}
    assert "--cov" in calls[0]
    assert "not selftest" in calls[0]
    assert f"--deselect={shards.BALANCE_TEST}" in calls[0]  # it can't check the list it is writing


def test_measure_keeps_the_old_list_when_the_tests_fail(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _, run = _runner(1, writes=True)
    assert shards.measure(run, tmp_path / "times.json") == 1
    assert not (tmp_path / "times.json").exists()
    assert "the tests failed" in capsys.readouterr().err


def test_main_says_how_to_use_it(capsys: pytest.CaptureFixture[str]) -> None:
    assert shards.main(["nothing"]) == 2
    assert "usage: python -m scripts.checks.shards measure" in capsys.readouterr().err
