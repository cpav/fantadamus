"""mvp-gate AT-7 (R4.1 to R4.3): `sqlfluff` has left the gate with its configuration, hook and dependency, and
Phase 0's tests of ruff and mypy run in the thorough run only (design C5). A committed `.sql` file fails
`tests/unit/test_repo_hygiene.py::test_no_sql_file_without_sqlfluff`."""

from __future__ import annotations

import os
import sys
import tomllib
from pathlib import Path

import yaml
from scripts.checks._common import run_command

ROOT = Path(__file__).resolve().parents[3]
PHASE_0 = {
    "tests/acceptance/test_local_gates.py::test_at1_format_lint_gate",
    "tests/acceptance/test_local_gates.py::test_at2_type_gate",
}


def test_at7_sqlfluff_is_gone() -> None:
    assert not (ROOT / ".sqlfluff").exists()
    hooks = yaml.safe_load((ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8"))
    assert all(hook["id"] != "sqlfluff" for repo in hooks["repos"] for hook in repo["hooks"])
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert not any(
        dep.startswith("sqlfluff") for deps in pyproject["dependency-groups"].values() for dep in deps
    )
    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    assert all(package["name"] != "sqlfluff" for package in lock["package"])


def _collected(expression: str) -> set[str]:
    env = {**os.environ, "PYTHONPATH": str(ROOT)}
    command = [sys.executable, "-m", "pytest", "--collect-only", "-p", "no:cacheprovider", "-m", expression]
    completed = run_command(
        [*command, "tests/acceptance/test_local_gates.py"], cwd=ROOT, env=env, timeout=120
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    return {line for line in completed.stdout.splitlines() if "::" in line}


def test_at7_phase_0s_tests_run_in_the_thorough_run_only() -> None:
    assert _collected("selftest") == PHASE_0
    assert _collected("not selftest").isdisjoint(PHASE_0)
    assert _collected("not selftest")
