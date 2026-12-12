"""mvp-gate AT-5 (R3.5): `make test-fast` runs no disk-bound test. Its selection is read from what make runs,
and collected; its time, under 20 seconds on the owner's Mac, is in task 2's pull request (design C3)."""

from __future__ import annotations

import os
import shlex
import sys
from pathlib import Path

from scripts.checks._common import run_command

ROOT = Path(__file__).resolve().parents[3]


def _collected(*selection: str) -> set[str]:
    env = {**os.environ, "HYPOTHESIS_PROFILE": "dev", "PYTHONPATH": str(ROOT)}
    command = [sys.executable, "-m", "pytest", "--collect-only", "-p", "no:cacheprovider", *selection]
    completed = run_command(command, cwd=ROOT, env=env, timeout=120)
    assert completed.returncode == 0, completed.stderr
    return {line for line in completed.stdout.splitlines() if "::" in line}


def test_at5_the_fast_loop_runs_no_disk_bound_test() -> None:
    dry = run_command(["make", "-n", "-s", "test-fast"], cwd=ROOT).stdout
    words = shlex.split(next(line for line in dry.splitlines() if " pytest " in line))
    selection = words[words.index("-m") : words.index("-m") + 2]
    fast = _collected(*selection)
    assert any(test.startswith("tests/property/") for test in fast)
    assert any(test.startswith("tests/unit/") for test in fast)
    assert fast.isdisjoint(_collected("-m", "disk"))
