"""mvp-split-ci AT-7 (R2.6, R4.1 to R4.3): nothing under `src/` changed, no check left the gate, no threshold
moved, no package was added, and the docs name the parts (design C8)."""

from __future__ import annotations

import ast
import sys
from pathlib import Path

from scripts.checks import run_all
from scripts.checks._common import run_command

ROOT = Path(__file__).resolve().parents[3]
APPROVED = "1f4945e7857db2a9c4ffabb64902dae80981ac11"
"""`main` once the design and the tasks were approved (#206), before the spec's first change."""
SIGNED_OFF = "609e1128e4ad204b70bc76bc3aba6a128ebb894a"
"""`main` once the spec was signed off (#212): what it changed lies between the two."""
GATE = [
    "lockfile",
    "tool-versions",
    "format",
    "lint",
    "types",
    "yaml",
    "markdown",
    "actions",
    "suppressions",
    "thresholds",
    "adr-lint",
    "contracts",
    "hook-config",
    "identities",
    "secrets",
    "tests",
    "coverage",
    "audit",
]
"""`make check`'s checks when the tasks were approved."""
SPEC = [
    "scripts/checks/coverage_gate.py",
    "scripts/checks/run_all.py",
    "scripts/checks/shards.py",
    "tests/conftest.py",
    "tests/disk_guard.py",
    "tests/shard_plugin.py",
]
"""The modules this spec added or changed, beside its own tests in each layer's `split/` folder."""


def _git(*args: str) -> str:
    completed = run_command(["git", *args], cwd=ROOT)
    assert completed.returncode == 0, completed.stderr
    return completed.stdout


def test_at7_nothing_under_src_changed() -> None:
    assert _git("diff", "--stat", APPROVED, SIGNED_OFF, "--", "src") == ""


def test_at7_no_check_left_the_gate_and_no_threshold_moved() -> None:
    """Every check of the gate at the approval is still in it, in order; a later spec may add one
    (mvp-online's `infra`)."""
    names = [check.name for check in run_all.GROUPS["all"]]
    assert [name for name in names if name in GATE] == GATE
    assert _git("diff", "--stat", APPROVED, SIGNED_OFF, "--", "config/thresholds.toml") == ""


def _imports(module: Path) -> set[str]:
    tree = ast.parse(module.read_text(encoding="utf-8"))
    found = {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
    found |= {
        node.module
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module and node.level == 0
    }
    return {name.split(".")[0] for name in found}


def test_at7_no_package_added() -> None:
    """The lockfile is as it was, and the spec's modules import the standard library, the project, and
    packages the lockfile already held (coverage came with pytest-cov)."""
    assert (
        _git("diff", "--stat", APPROVED, SIGNED_OFF, "--", "uv.lock", "pyproject.toml").count("uv.lock") == 0
    )
    allowed = set(sys.stdlib_module_names) | {"fantadamus", "tests", "scripts"}
    allowed |= {"pytest", "_pytest", "hypothesis", "yaml", "mcp", "coverage"}
    for module in [ROOT / name for name in SPEC] + sorted(ROOT.glob("tests/*/split/test_*.py")):
        assert _imports(module) <= allowed, module


def test_at7_the_docs_name_the_parts() -> None:
    quality = (ROOT / ".kiro" / "steering" / "quality.md").read_text(encoding="utf-8")
    for name in ("make\ncheck-quick", "check-shard SHARD=<i>", "check-coverage", "make\nshard-times"):
        assert " ".join(name.split()) in " ".join(quality.split()), name
    runbook = (ROOT / "docs" / "runbooks" / "github-setup.md").read_text(encoding="utf-8")
    assert "`check` is the gate's last job" in runbook
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "(docs/reports/spec-mvp-split-ci.md)" in readme
    assert (ROOT / "docs" / "reports" / "spec-mvp-split-ci.md").exists()
