"""mvp-split-ci R3.2 (design C6): a run that tests prints its runner's processor and cores first, so that the
fast and the slow runners can be told apart."""

from __future__ import annotations

import subprocess
from collections.abc import Sequence

import pytest
from scripts.checks import run_all

CPUINFO = (
    "processor\t: 0\nvendor_id\t: AuthenticAMD\n"
    "model name\t: AMD EPYC 7763 64-Core Processor\n\nprocessor\t: 1\n"
)


def test_the_model_from_cpuinfo() -> None:
    assert run_all.model_from_cpuinfo(CPUINFO) == "AMD EPYC 7763 64-Core Processor"


def test_unknown_without_a_model() -> None:
    assert run_all.model_from_cpuinfo("processor\t: 0\nmodel name\t:\n") is None
    assert run_all.runner_line(None, None) == "runner: unknown, ? cores"
    assert run_all.runner_line("Intel Xeon", 4) == "runner: Intel Xeon, 4 cores"


def _ok(args: Sequence[str], env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(list(args), 0, stdout="", stderr="")


@pytest.mark.parametrize(("name", "printed"), [("tests", True), ("thorough", True), ("lint", False)])
def test_the_runner_is_named_before_a_run_that_tests(
    name: str, printed: bool, capsys: pytest.CaptureFixture[str]
) -> None:
    checks = [run_all.Check(name, (name,))]
    assert (
        run_all.run_checks(checks, run=_ok, capture=_ok, env={}, describe=lambda: "runner: X, 4 cores") == 0
    )
    out = capsys.readouterr().out
    assert out.startswith("runner: X, 4 cores\n") is printed


def test_this_machine_is_described() -> None:
    assert run_all.describe_runner().startswith("runner: ")
