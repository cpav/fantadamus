"""The infrastructure's offline checks (mvp-online R7.2, design C7; ADR-0002).

For every Terraform module under `infra/` (a folder holding `.tf` files): `terraform fmt -check` over all of
them, then for each `init` without a backend, `validate`, `test` (with the mock providers the tests declare)
and `tflint` with its bundled rules; then `checkov` once over all of them, from its own environment in
`bin/checkov`, with no download and no update check. No AWS credentials are read: the configuration and
credentials files are `/dev/null`, and no AWS variable is passed on. `terraform init` installs the providers
the lock file pins, from the plugin cache when it has them.

Usage: python -m scripts.checks.infra"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

from scripts.checks._common import CheckResult, report, run_command

NAME = "infra"
ROOT = Path(__file__).resolve().parents[2]
INFRA = ROOT / "infra"
TERRAFORM = str(ROOT / "bin" / "terraform")
TFLINT = str(ROOT / "bin" / "tflint")
CHECKOV = str(ROOT / "bin" / "checkov" / "bin" / "checkov")
CHECKOV_ENV = {"SKIP_PACKAGE_UPDATE_CHECK": "True", "BC_SKIP_MAPPING": "TRUE"}
"""No look at PyPI for a newer checkov, and no download of the platform's check mapping."""
PLUGIN_CACHE = Path.home() / ".cache" / "fantadamus" / "terraform-plugins"

Run = Callable[..., subprocess.CompletedProcess[str]]
SNAPSHOT = "plan.snapshot.json"
VARS = "tests/snapshot.tfvars"
VOLATILE = {"source_code_hash", "filename"}
"""What changes with each build of the zip, not with the stack."""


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


def normalise(plan: Mapping[str, Any]) -> dict[str, Any]:
    """The planned resources, by address, without what changes with each build (mvp-online R7.2)."""
    resources = plan["planned_values"]["root_module"].get("resources", [])
    kept = [
        {
            "address": item["address"],
            "type": item["type"],
            "values": {key: value for key, value in item["values"].items() if key not in VOLATILE},
        }
        for item in resources
    ]
    return {"resources": sorted(kept, key=lambda item: item["address"])}


def planned(module: Path, run: Run) -> dict[str, Any] | str:
    """The module's plan, made offline on a copy with a local backend: the plan's JSON, or what failed."""
    env = {**_env(), "AWS_ACCESS_KEY_ID": "offline", "AWS_SECRET_ACCESS_KEY": "offline"}
    env["AWS_EC2_METADATA_DISABLED"] = "true"
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / module.name
        shutil.copytree(module, copy, ignore=shutil.ignore_patterns(".terraform", "*.tfstate*"))
        (copy / "backend_override.tf").write_text('terraform {\n  backend "local" {}\n}\n', encoding="utf-8")
        plan_args = ["plan", "-input=false", "-lock=false", "-refresh=false", "-no-color"]
        steps = [
            [TERRAFORM, f"-chdir={copy}", "init", "-input=false", "-no-color"],
            [TERRAFORM, f"-chdir={copy}", *plan_args, f"-var-file={VARS}", "-out=snapshot.tfplan"],
        ]
        for args in steps:
            done = run(args, env=env)
            if done.returncode != 0:
                said = (done.stderr or done.stdout).strip().splitlines()
                return f"terraform {args[2]}: {said[-1] if said else 'failed'}"
        shown = run([TERRAFORM, f"-chdir={copy}", "show", "-json", "snapshot.tfplan"], env=env)
        if shown.returncode != 0:
            return "terraform show failed"
        plan: dict[str, Any] = json.loads(shown.stdout)
        return plan


def _snapshot(module: Path, run: Run, *, write: bool) -> str | None:
    """The module's snapshot compared with a fresh plan, or written: what differs, or None."""
    plan = planned(module, run)
    if isinstance(plan, str):
        return plan
    fresh = json.dumps(normalise(plan), indent=1, sort_keys=True) + "\n"
    if write:
        (module / SNAPSHOT).write_text(fresh, encoding="utf-8")
        return None
    if (module / SNAPSHOT).read_text(encoding="utf-8") != fresh:
        again = "python -m scripts.checks.infra --write"
        return f"the plan differs from {SNAPSHOT}: run `{again}` and review the diff"
    return None


def _checkov(root: Path, run: Run, env: Mapping[str, str]) -> str | None:
    """checkov's findings over every module: each check and resource, or why it failed, or None."""
    args = [CHECKOV, "--directory", str(root), "--framework", "terraform", "--skip-download", "--quiet"]
    done = run([*args, "--compact", "--output", "json"], env={**env, **CHECKOV_ENV})
    if done.returncode == 0:
        return None
    try:
        said: Any = json.loads(done.stdout)
    except json.JSONDecodeError:
        said = []
    reports = said if isinstance(said, list) else [said]
    findings = [
        f"{item['check_id']} on {item['resource']} ({str(item['file_path']).lstrip('/')})"
        for one in reports
        if isinstance(one, dict)
        for item in one.get("results", {}).get("failed_checks", [])
    ]
    if findings:
        return ", ".join(findings)
    lines = (done.stderr or done.stdout).strip().splitlines()
    return lines[-1] if lines else "failed"


def check(root: Path = INFRA, run: Run = _default_run, *, write: bool = False) -> CheckResult:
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
        else:
            if (module / SNAPSHOT).is_file() or (write and (module / VARS).is_file()):
                differs = _snapshot(module, run, write=write)
                if differs is not None:
                    problems.append(f"{name}: {differs}")
    found_by_checkov = _checkov(root, run, env)
    if found_by_checkov is not None:
        problems.append(f"infra: checkov: {found_by_checkov}")
    if problems:
        return CheckResult(NAME, ok=False, message="; ".join(problems))
    return CheckResult(NAME, ok=True, message=f"{len(found)} module{'' if len(found) == 1 else 's'}")


def main(argv: Sequence[str] | None = None) -> int:
    return report(check(write="--write" in (sys.argv[1:] if argv is None else argv)))


if __name__ == "__main__":
    raise SystemExit(main())
