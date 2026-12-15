"""Fail when uv.lock is out of date with pyproject.toml (R3.4), the project's and checkov's own."""

from __future__ import annotations

from pathlib import Path

from scripts.checks._common import CHECKOV_PROJECT, CheckResult, Runner, report, run_command

__all__ = ["CHECK", "CHECKOV_PROJECT", "ROOT", "Runner", "check"]

ROOT = Path(__file__).resolve().parents[2]
CHECK = ("uv", "lock", "--check")


def check(run: Runner = run_command) -> CheckResult:
    """Run `uv lock --check` for each lock, which exits non-zero when the lockfile needs updating."""
    completed = run(list(CHECK))
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout).strip().splitlines()
        reason = detail[0] if detail else "uv.lock is out of date"
        return CheckResult("lockfile", ok=False, message=f"{reason}; run `uv lock` and commit uv.lock")
    if run([*CHECK, "--project", str(CHECKOV_PROJECT)]).returncode != 0:
        where = CHECKOV_PROJECT.relative_to(ROOT)
        message = f"{where}/uv.lock is out of date; run `uv lock --project {where}` and commit it"
        return CheckResult("lockfile", ok=False, message=message)
    return CheckResult("lockfile", ok=True)


if __name__ == "__main__":
    raise SystemExit(report(check()))
