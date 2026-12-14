"""The infrastructure's offline checks (mvp-online R7.2, design C7; ADR-0002).

For every Terraform module under `infra/` (a folder holding `.tf` files): `terraform fmt -check` over all of
them, then for each `init` without a backend, `validate`, `test` (with the mock providers the tests declare)
and `tflint` with its bundled rules. No AWS credentials are read: the configuration and credentials files are
`/dev/null`, and no AWS variable is passed on. `terraform init` installs the providers the lock file pins,
from the plugin cache when it has them.

Usage: python -m scripts.checks.infra"""

from __future__ import annotations

import os
import subprocess
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from scripts.checks._common import CheckResult, report, run_command

NAME = "infra"
ROOT = Path(__file__).resolve().parents[2]
INFRA = ROOT / "infra"
TERRAFORM = str(ROOT / "bin" / "terraform")
TFLINT = str(ROOT / "bin" / "tflint")
PLUGIN_CACHE = Path.home() / ".cache" / "fantadamus" / "terraform-plugins"

Run = Callable[..., subprocess.CompletedProcess[str]]


def modules(root: Path = INFRA) -> list[Path]:
    """Each folder under `root` that holds `.tf` files, but for Terraform's own."""
    if not root.is_dir():
        return []
    found = {path.parent for path in root.rglob("*.tf") if ".terraform" not in path.parts}
    return sorted(found)


def _env() -> dict[str, str]:
    """The run's environment, with every AWS variable removed and the credentials' files pointed nowhere."""
    kept = {key: value for key, value in os.environ.items() if not key.startswith("AWS_")}
    PLUGIN_CACHE.mkdir(parents=True, exist_ok=True)
    return {
        **kept,
        "AWS_CONFIG_FILE": "/dev/null",
        "AWS_SHARED_CREDENTIALS_FILE": "/dev/null",
        "TF_IN_AUTOMATION": "1",
        "TF_PLUGIN_CACHE_DIR": str(PLUGIN_CACHE),
    }


def _default_run(
    args: Sequence[str], *, env: Mapping[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    return run_command(args, cwd=ROOT, env=env)


def check(root: Path = INFRA, run: Run = _default_run) -> CheckResult:
    found = modules(root)
    if not found:
        return CheckResult(NAME, ok=True, message="no module yet")
    env = _env()
    problems: list[str] = []

    def step(where: str, what: str, args: Sequence[str]) -> bool:
        completed = run(args, env=env)
        if completed.returncode != 0:
            said = (completed.stderr or completed.stdout).strip().splitlines()
            problems.append(f"{where}: {what}: {said[-1] if said else 'failed'}")
        return completed.returncode == 0

    step("infra", "terraform fmt", [TERRAFORM, "fmt", "-check", "-recursive", str(root)])
    for module in found:
        name = module.relative_to(root).as_posix()
        steps = [
            ("terraform init", [TERRAFORM, f"-chdir={module}", "init", "-backend=false", "-input=false"]),
            ("terraform validate", [TERRAFORM, f"-chdir={module}", "validate", "-no-color"]),
            ("terraform test", [TERRAFORM, f"-chdir={module}", "test", "-no-color"]),
            ("tflint", [TFLINT, f"--chdir={module}", "--no-color"]),
        ]
        for what, args in steps:
            if not step(name, what, args):
                break  # a module that doesn't initialise can't be validated
    if problems:
        return CheckResult(NAME, ok=False, message="; ".join(problems))
    return CheckResult(NAME, ok=True, message=f"{len(found)} module{'' if len(found) == 1 else 's'}")


def main() -> int:
    return report(check())


if __name__ == "__main__":
    raise SystemExit(main())
