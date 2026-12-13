"""mvp-split-ci AT-3 (R2.2; design C4): the coverage check adds up the parts' data files before it gates, and
names a part that wrote none. Each part measures a four-line module in a process of its own, with branches, as
the tests' own runs do."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from scripts.checks import coverage_gate
from scripts.checks._common import run_command

SOURCE = "def half(x):\n    if x:\n        return 1\n    return 2\n"


@pytest.fixture
def root(tmp_path: Path) -> Path:
    """A project with one four-line module and its coverage settings, as `pyproject.toml` gives them."""
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "mod.py").write_text(SOURCE, encoding="utf-8")
    settings = f'[tool.coverage.run]\nbranch = true\nsource = ["{tmp_path / "pkg"}"]\n'
    (tmp_path / "pyproject.toml").write_text(settings, encoding="utf-8")
    return tmp_path


MEASURE = """
import sys
import coverage
root, part, argument = sys.argv[1], sys.argv[2], int(sys.argv[3])
measured = coverage.Coverage(data_file=f"{root}/.coverage.{part}", branch=True, config_file=False)
measured.start()
sys.path.insert(0, root)
import pkg.mod
pkg.mod.half(argument)
measured.stop()
measured.save()
"""


def _part(root: Path, part: str, argument: int) -> None:
    completed = run_command([sys.executable, "-c", MEASURE, str(root), part, str(argument)], env={})
    assert completed.returncode == 0, completed.stderr


def _totals(root: Path) -> tuple[int, int, int, int]:
    totals = json.loads((root / "coverage.json").read_text(encoding="utf-8"))["totals"]
    return (
        totals["covered_lines"],
        totals["num_statements"],
        totals["covered_branches"],
        totals["num_branches"],
    )


def test_at3_a_missing_part_is_named(root: Path) -> None:
    _part(root, "shard-1", 1)
    result = coverage_gate.run(["shard-1", "shard-2"], root)
    assert not result.ok
    assert result.message == "no coverage from shard-2: did its tests run?"


def test_at3_two_parts_add_up(root: Path) -> None:
    _part(root, "shard-1", 1)
    _part(root, "shard-2", 0)
    result = coverage_gate.run(["shard-1", "shard-2"], root)
    assert _totals(root) == (4, 4, 2, 2)
    assert result.ok, result.message
    assert (root / ".coverage.shard-1").exists()  # kept, so the check can run again
    assert coverage_gate.run(["shard-1", "shard-2"], root).ok


def test_at3_below_a_floor_fails(root: Path) -> None:
    _part(root, "all", 1)
    result = coverage_gate.run(["all"], root)
    assert _totals(root) == (3, 4, 1, 2)
    assert not result.ok
    assert result.message.startswith("line coverage 75.0% < ")


def test_the_check_is_told_its_parts(capsys: pytest.CaptureFixture[str]) -> None:
    assert coverage_gate.main(["--parts"]) == 2
    assert coverage_gate.main(["all"]) == 2
    assert "usage: python -m scripts.checks.coverage_gate [--parts" in capsys.readouterr().err
