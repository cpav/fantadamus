"""mvp-online R7.2 (design C7; ADR-0002): the infrastructure's offline checks, for every Terraform module
under `infra/`, with no AWS credentials."""

from __future__ import annotations

import subprocess
from collections.abc import Mapping, Sequence
from pathlib import Path

from scripts.checks import infra, run_all
from scripts.checks._common import run_command


class Runner:
    def __init__(self, failing: str | None = None) -> None:
        self.calls: list[tuple[tuple[str, ...], dict[str, str]]] = []
        self.failing = failing

    def __call__(
        self, args: Sequence[str], *, env: Mapping[str, str] | None = None
    ) -> subprocess.CompletedProcess[str]:
        self.calls.append((tuple(args), dict(env or {})))
        failed = self.failing is not None and self.failing in " ".join(args)
        return subprocess.CompletedProcess(args, 1 if failed else 0, "", "Error: broken" if failed else "")


def _module(root: Path, name: str) -> Path:
    (root / name).mkdir(parents=True)
    (root / name / "main.tf").write_text("terraform {}\n", encoding="utf-8")
    return root / name


def test_no_module_yet_passes(tmp_path: Path) -> None:
    runner = Runner()
    result = infra.check(root=tmp_path, run=runner)
    assert result.ok
    assert result.message == "no module yet"
    assert runner.calls == []


def test_each_module_is_formatted_initialised_validated_tested_and_linted(tmp_path: Path) -> None:
    bootstrap, stack = _module(tmp_path, "bootstrap"), _module(tmp_path, "stack")
    (tmp_path / "stack" / ".terraform").mkdir()  # init's folder is no module
    runner = Runner()
    result = infra.check(root=tmp_path, run=runner)
    assert result.ok, result.message
    steps = [call[0] for call in runner.calls]
    assert steps[0][1:] == ("fmt", "-check", "-recursive", str(tmp_path))
    for module in (bootstrap, stack):
        assert (infra.TERRAFORM, f"-chdir={module}", "init", "-backend=false", "-input=false") in steps
        assert (infra.TERRAFORM, f"-chdir={module}", "validate", "-no-color") in steps
        assert (infra.TERRAFORM, f"-chdir={module}", "test", "-no-color") in steps
        assert (infra.TFLINT, f"--chdir={module}", "--no-color") in steps
    assert result.message == "2 modules"


def test_no_aws_credentials_are_read(tmp_path: Path) -> None:
    _module(tmp_path, "stack")
    runner = Runner()
    infra.check(root=tmp_path, run=runner)
    for _, env in runner.calls:
        assert env["AWS_CONFIG_FILE"] == "/dev/null"
        assert env["AWS_SHARED_CREDENTIALS_FILE"] == "/dev/null"
        assert "AWS_ACCESS_KEY_ID" not in env
        assert env["TF_IN_AUTOMATION"] == "1"


def test_a_failure_names_its_module_and_step(tmp_path: Path) -> None:
    _module(tmp_path, "stack")
    result = infra.check(root=tmp_path, run=Runner(failing="validate"))
    assert not result.ok
    assert "stack: terraform validate: Error: broken" in result.message


def test_the_infra_check_runs_with_the_quick_checks() -> None:
    assert "infra" in [check.name for check in run_all.GROUPS["quick"]]
    assert "infra" in [check.name for check in run_all.GROUPS["all"]]
    assert [check.name for check in run_all.GROUPS["infra"]] == ["infra"]


def test_make_check_infra_runs_the_infra_group() -> None:
    dry = run_command(["make", "-n", "-s", "check-infra"], cwd=infra.ROOT).stdout
    assert "run_all infra" in dry
