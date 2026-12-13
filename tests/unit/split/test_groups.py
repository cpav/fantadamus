"""mvp-split-ci AT-4 (R2.1, R2.3; design C3): CI's groups are exactly `make check`, in parts, and each has its
make target."""

from __future__ import annotations

import subprocess
from collections.abc import Sequence
from pathlib import Path

from scripts.checks import run_all, shards
from scripts.checks._common import run_command

ROOT = Path(__file__).resolve().parents[3]

SHARD_GROUPS = [f"shard-{index}" for index in range(1, shards.SHARDS + 1)]


def _names(group: str) -> list[str]:
    return [check.name for check in run_all.GROUPS[group]]


def _check(group: str, name: str) -> run_all.Check:
    return next(check for check in run_all.GROUPS[group] if check.name == name)


def test_at4_the_parts_are_exactly_make_check() -> None:
    parts = [
        *_names("quick"),
        *(name for group in SHARD_GROUPS for name in _names(group)),
        *_names("coverage"),
    ]
    assert sorted(set(parts)) == sorted(_names("all"))
    assert (
        len(parts) == len(_names("all")) + shards.SHARDS - 1
    )  # `tests` once per part, every other check once
    assert {"tests", "coverage"}.isdisjoint(_names("quick"))
    whole = _check("all", "tests")
    for index, group in enumerate(SHARD_GROUPS, start=1):
        assert _names(group) == ["tests"]
        part = _check(group, "tests")
        assert part.command == (*whole.command, "--shard", f"{index}/{shards.SHARDS}")
        assert dict(part.env) == {"COVERAGE_FILE": f".coverage.{group}"}
    assert dict(whole.env) == {"COVERAGE_FILE": ".coverage.all"}
    assert _check("all", "coverage").command[-2:] == ("--parts", "all")
    assert _check("coverage", "coverage").command[-(shards.SHARDS + 1) :] == ("--parts", *SHARD_GROUPS)


def test_at4_the_tests_write_their_coverage_and_report_none() -> None:
    command = _check("all", "tests").command
    assert "--cov" in command
    assert "--cov-report=" in command
    assert not any(arg.startswith("--cov-report=") and arg != "--cov-report=" for arg in command)


def test_each_group_has_its_make_target() -> None:
    def dry(*args: str) -> str:
        return run_command(["make", "-n", "-s", *args], cwd=ROOT).stdout

    assert "run_all quick" in dry("check-quick")
    assert "run_all shard-2" in dry("check-shard", "SHARD=2")
    assert "run_all coverage" in dry("check-coverage")
    assert "run_all all" in dry("check")


def test_a_checks_own_environment_reaches_its_command() -> None:
    seen: dict[str, dict[str, str]] = {}

    def run(args: Sequence[str], env: dict[str, str]) -> subprocess.CompletedProcess[str]:
        seen[args[0]] = env
        return subprocess.CompletedProcess(list(args), 0, stdout="", stderr="")

    checks = [
        run_all.Check("tests", ("tests",), (("COVERAGE_FILE", ".coverage.shard-1"),)),
        run_all.Check("lint", ("lint",)),
    ]
    assert (
        run_all.run_checks(checks, run=run, capture=run, env={"KEEP": "1"}, describe=lambda: "runner: X") == 0
    )
    assert seen["tests"] == {"KEEP": "1", "COVERAGE_FILE": ".coverage.shard-1"}
    assert seen["lint"] == {"KEEP": "1"}
