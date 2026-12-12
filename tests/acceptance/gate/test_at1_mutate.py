"""mvp-gate AT-1 (R1.1 to R1.5): `make mutate` runs again on the owner's Intel Mac (design C1).

pytest is held below 9.2, which dropped the `_nodeid` that `mutmut` 3.7 reads, for as long as the
lockfile's `mutmut` is one that reads it; Dependabot skips pytest 9.2 and later, with its reason; and a run
that can't start, or names a part that doesn't exist, fails before any mutant is made. The run itself, on one
module, is in task 1's pull request."""

from __future__ import annotations

import os
import tomllib
from pathlib import Path

import yaml
from scripts.checks._common import run_command

ROOT = Path(__file__).resolve().parents[3]
NO_UV = "/usr/bin:/bin"  # make, perl and bash, and no uv


def _locked(name: str) -> tuple[int, ...]:
    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    version = next(package["version"] for package in lock["package"] if package["name"] == name)
    return tuple(int(part) for part in version.split(".")[:3])


def _make(*args: str) -> tuple[int, str]:
    env = {"PATH": NO_UV, "HOME": os.environ.get("HOME", str(Path.home()))}
    completed = run_command(["make", "-s", *args], cwd=ROOT, env=env, timeout=60)
    return completed.returncode, completed.stderr


def test_at1_pytest_is_held_while_mutmut_reads_nodeid() -> None:
    """`mutmut` before 3.8 reads `item._nodeid`, which pytest 9.2 removed; every later `mutmut` needs libcst
    1.9, which doesn't install on the owner's Intel Mac."""
    if _locked("mutmut") < (3, 8):
        assert _locked("pytest") < (9, 2)


def test_at1_a_run_that_cannot_start_fails() -> None:
    code, err = _make("mutate")
    assert code != 0
    assert "cannot start uv" in err


def test_at1_an_unknown_part_fails() -> None:
    code, err = _make("mutate", "PART=nothing")
    assert code != 0
    assert "no part 'nothing'" in err
    assert "engine rest" in err


def test_at1_dependabot_skips_pytest_9_2() -> None:
    config = yaml.safe_load((ROOT / ".github" / "dependabot.yml").read_text(encoding="utf-8"))
    uv = next(update for update in config["updates"] if update["package-ecosystem"] == "uv")
    ignored = {rule["dependency-name"]: rule["versions"] for rule in uv["ignore"]}
    assert ignored["pytest"] == [">=9.2"]
    assert ignored["mutmut"] == [">=3.8"]
