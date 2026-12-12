"""mvp-gate AT-10 (R6.2, R7.3, R7.4): the docs name what the spec changed, from the names the code uses, and
the spec adds no dependency (design C8)."""

from __future__ import annotations

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def test_at10_the_docs_name_the_thorough_run_and_the_counts() -> None:
    quality = (ROOT / ".kiro" / "steering" / "quality.md").read_text(encoding="utf-8")
    for name in ("make check-thorough", "hypothesis_disk_examples", "disk_bound", "PART=engine"):
        assert name in quality, name
    assert "sqlfluff" not in quality.split("| Lint |", 1)[1].split("\n", 1)[0]
    adr = (ROOT / "docs" / "adr" / "0001-tool-choices.md").read_text(encoding="utf-8")
    assert "sqlfluff" in adr.split("## Amendments", 1)[1]


SPEC = [
    "scripts/checks/run_all.py",
    "tests/conftest.py",
    "tests/disk_guard.py",
    "tests/hypothesis_profiles.py",
    "tests/lineup_harness.py",
    "tests/property/conftest.py",
    "tests/tool_cache.py",
    "tests/unit/scoreline/test_check_parts.py",
    "tests/unit/scoreline/test_fit_by_hand.py",
    "tests/unit/scoreline/test_flip.py",
    "tests/unit/scoreline/test_terms_at_values.py",
]
"""The modules this spec added or changed, beside its own tests in each layer's `gate/` folder."""


def _imports(module: Path) -> set[str]:
    tree = ast.parse(module.read_text(encoding="utf-8"))
    found = {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
    found |= {
        node.module
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module and node.level == 0
    }
    return {name.split(".")[0] for name in found}


def test_at10_no_dependency_added() -> None:
    """What the spec's modules import is the standard library, the project's own code, and what the lockfile
    already held: the test tools, PyYAML, and the product's own dependencies. Nothing under `src/` changed,
    and eight packages left the lockfile with `sqlfluff` (AT-7)."""
    allowed = set(sys.stdlib_module_names) | {"fantadamus", "tests", "scripts"}
    allowed |= {"pytest", "_pytest", "hypothesis", "yaml", "mcp", "duckdb", "pydantic"}
    modules = [ROOT / name for name in SPEC] + sorted(ROOT.glob("tests/*/gate/test_*.py"))
    for module in modules:
        assert _imports(module) <= allowed, module
