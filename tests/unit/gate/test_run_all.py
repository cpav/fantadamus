"""mvp-gate task 3 (R3.3, R4.1, R4.3): what `make check` and `make check-thorough` run (design C4, C5)."""

from __future__ import annotations

from scripts.checks import run_all


def _names(group: str) -> list[str]:
    return [check.name for check in run_all.GROUPS[group]]


def _tests(group: str) -> tuple[str, ...]:
    return next(check.command for check in run_all.GROUPS[group] if check.name in {"tests", "thorough"})


def test_the_gate_runs_no_sqlfluff_and_no_selftest() -> None:
    assert "sql" not in _names("all")
    command = _tests("all")
    assert command[command.index("-m") + 1] == "not selftest"
    assert "--cov" in command
    assert run_all.check_env({})["HYPOTHESIS_PROFILE"] == "ci"


def test_the_thorough_run_runs_every_property_test_and_the_selftests() -> None:
    assert _names("thorough") == ["thorough"]
    command = _tests("thorough")
    assert command[command.index("-m") + 1] == "property or disk or selftest"
    assert "--cov" not in command
    assert "thorough" in run_all.ALONE
    assert run_all.check_env({}, profile="thorough")["HYPOTHESIS_PROFILE"] == "thorough"
