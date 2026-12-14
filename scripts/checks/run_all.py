"""Run a group of checks, keep going past failures, and print one PASS/FAIL line per check (R1.1 to R1.3).

`make check` runs the group `all` (static + tests + coverage + audit) on the owner's Mac. CI runs the same
checks in parts, as parallel jobs (R1.2; mvp-split-ci design C3): `quick` (the static checks and the audit),
one `shard-<i>` per part of the tests, and `coverage`, which adds up the parts' coverage and gates on it. The
weekly workflow runs `audit` and `thorough`. Every check gets the `ci` Hypothesis profile, or `thorough` for
the thorough run, and no AWS credentials (R1.6, R7.3).

Usage: python -m scripts.checks.run_all <group>"""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from scripts.checks import shards
from scripts.checks._common import run_command

UV = ("uv", "run", "--frozen")
# The test suite uses every core, and the coverage gate reads what it wrote: these two run on their own,
# after the other checks have run side by side, a few at a time.
ALONE = {"tests", "coverage", "thorough"}
TESTING = {"tests", "thorough"}
"""Checks that run tests: a run with one names its runner first (mvp-split-ci R3.2)."""
PARALLEL = 4
AWS_BLOCKERS = {"AWS_CONFIG_FILE": "/dev/null", "AWS_SHARED_CREDENTIALS_FILE": "/dev/null"}

Runner = Callable[[Sequence[str], dict[str, str]], subprocess.CompletedProcess[str]]


@dataclass(frozen=True)
class Check:
    name: str
    command: tuple[str, ...]
    env: tuple[tuple[str, str], ...] = ()
    """Set for this check only, on top of the run's environment."""


def _module(name: str, *args: str) -> tuple[str, ...]:
    return (*UV, "python", "-m", f"scripts.checks.{name}", *args)


STATIC = [
    Check("lockfile", _module("lockfile")),
    Check("tool-versions", _module("tool_versions")),
    Check("format", (*UV, "ruff", "format", "--check", ".")),
    Check("lint", (*UV, "ruff", "check", "--no-cache", ".")),
    Check("types", (*UV, "mypy")),
    Check("yaml", (*UV, "yamllint", "--strict", ".")),
    Check("markdown", (*UV, "pre-commit", "run", "markdownlint-cli2", "--all-files")),
    Check("actions", _module("actions")),
    Check("suppressions", _module("suppressions")),
    Check("thresholds", _module("thresholds")),
    Check("adr-lint", _module("adr_lint")),
    Check("contracts", _module("contracts")),
    Check("hook-config", _module("hook_config")),
    Check("identities", _module("identities", "--tree")),
    Check("secrets", _module("secrets", "--history")),
    Check("infra", _module("infra")),  # mvp-online R7.2
]
# Phase 0's tests of ruff and mypy run in the thorough run instead (mvp-gate R4.3).
PYTEST = (*UV, "pytest", "-m", "not selftest", "-n", "4", "--dist", "worksteal")


def tests_check(part: str, *select: str) -> Check:
    """The tests, or one part of them, writing their coverage to `.coverage.<part>` for the coverage check to
    add up (mvp-split-ci design C3, C4)."""
    return Check(
        "tests", (*PYTEST, "--cov", "--cov-report=", *select), (("COVERAGE_FILE", f".coverage.{part}"),)
    )


def coverage_check(*parts: str) -> Check:
    return Check("coverage", _module("coverage_gate", "--parts", *parts))


SHARD_PARTS = [f"shard-{index}" for index in range(1, shards.SHARDS + 1)]
TESTS = [tests_check("all"), coverage_check("all")]
AUDIT = [Check("audit", _module("audit"))]
# Every property test with 500 examples, the disk-bound ones included, and Phase 0's tests of ruff and mypy:
# weekly in CI and at each phase gate, under the `thorough` profile (mvp-gate R3.3, R4.3).
THOROUGH = [
    Check(
        "thorough",
        (
            *UV,
            "pytest",
            "-m",
            "property or disk or selftest",
            "-n",
            "4",
            "--dist",
            "worksteal",
            "-p",
            "no:cacheprovider",
        ),
    )
]

GROUPS: dict[str, list[Check]] = {
    "static": STATIC,
    "infra": [check for check in STATIC if check.name == "infra"],
    "tests": TESTS,
    "audit": AUDIT,
    "thorough": THOROUGH,
    # CI's parts of `make check`, as parallel jobs (mvp-split-ci design C3, C5).
    "quick": [*STATIC, *AUDIT],
    **{
        part: [tests_check(part, "--shard", f"{index}/{shards.SHARDS}")]
        for index, part in enumerate(SHARD_PARTS, start=1)
    },
    "coverage": [coverage_check(*SHARD_PARTS)],
    "all": [*STATIC, *TESTS, *AUDIT],
}


def check_env(base: Mapping[str, str], profile: str = "ci") -> dict[str, str]:
    """The environment for checks: no AWS credentials or profiles, and a Hypothesis profile, `ci` unless the
    thorough run asks for `thorough`."""
    env = {key: value for key, value in base.items() if not key.startswith("AWS_")}
    env.update(AWS_BLOCKERS)
    env["HYPOTHESIS_PROFILE"] = profile
    return env


def model_from_cpuinfo(text: str) -> str | None:
    """The processor's model, from `/proc/cpuinfo`'s text on Linux."""
    for line in text.splitlines():
        key, colon, value = line.partition(":")
        if colon and key.strip() == "model name" and value.strip():
            return value.strip()
    return None


def runner_line(model: str | None, cores: int | None) -> str:
    return f"runner: {model or 'unknown'}, {cores or '?'} cores"


def describe_runner() -> str:
    """This machine's processor and cores: `/proc/cpuinfo` on Linux, `sysctl` on macOS (mvp-split-ci C6)."""
    cpuinfo = Path("/proc/cpuinfo")
    model = None
    if cpuinfo.exists():
        model = model_from_cpuinfo(cpuinfo.read_text(encoding="utf-8", errors="replace"))
    elif sys.platform == "darwin":
        completed = run_command(("sysctl", "-n", "machdep.cpu.brand_string"))
        model = completed.stdout.strip() if completed.returncode == 0 else None
    return runner_line(model, os.cpu_count())


def _run(command: Sequence[str], env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    """Run with output streaming to the terminal, so long checks show progress."""
    return subprocess.run(list(command), env=env, check=False, text=True)  # noqa: S603  # reason: fixed commands defined in this module


def _capture(command: Sequence[str], env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    """Run with output captured, for checks that run side by side."""
    return run_command(command, env=env)


def _print(completed: subprocess.CompletedProcess[str]) -> None:
    for stream, text in ((sys.stdout, completed.stdout), (sys.stderr, completed.stderr)):
        if text:
            print(text, end="", file=stream, flush=True)


def run_checks(
    checks: Sequence[Check],
    run: Runner = _run,
    env: dict[str, str] | None = None,
    capture: Runner = _capture,
    describe: Callable[[], str] = describe_runner,
) -> int:
    """Run the quick checks side by side, then the test suite on its own; report every check in order."""
    env = check_env(os.environ) if env is None else env
    if any(check.name in TESTING for check in checks):
        print(describe(), flush=True)
    results: dict[str, bool] = {}
    quick = [check for check in checks if check.name not in ALONE]
    with ThreadPoolExecutor(max_workers=PARALLEL) as pool:
        futures = {
            check.name: pool.submit(capture, check.command, {**env, **dict(check.env)}) for check in quick
        }
        for check in quick:
            completed = futures[check.name].result()
            print(f"==> {check.name}", flush=True)
            _print(completed)
            results[check.name] = completed.returncode == 0
    for check in checks:
        if check.name in ALONE:
            print(f"==> {check.name}", flush=True)
            completed = run(check.command, {**env, **dict(check.env)})
            _print(completed)
            results[check.name] = completed.returncode == 0
    if not checks:
        print("nothing to check in this group yet")
    for check in checks:
        print(f"{'PASS' if results[check.name] else 'FAIL'} {check.name}")
    failed = sum(1 for ok in results.values() if not ok)
    print(f"{len(results) - failed} passed, {failed} failed")
    return 1 if failed else 0


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 1 or args[0] not in GROUPS:
        print(f"usage: python -m scripts.checks.run_all {{{','.join(GROUPS)}}}", file=sys.stderr)
        return 2
    profile = "thorough" if args[0] == "thorough" else "ci"
    return run_checks(GROUPS[args[0]], env=check_env(os.environ, profile))


if __name__ == "__main__":
    raise SystemExit(main())
