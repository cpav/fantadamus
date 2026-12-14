"""mvp-app AT-11 (R9.1, R9.3): no package added, and the docs name what the spec built."""

from __future__ import annotations

from pathlib import Path

from scripts.checks._common import run_command

ROOT = Path(__file__).resolve().parents[3]
APPROVED = "9d26dde3f771a474db5ae1eaa535df585261456e"
"""`main` once the design and the tasks were approved (#214), before the spec's first change."""
LAST = "760e7b3ec01c825d89d963da5201bcc92d47a1bd"
"""`main` once the spec's last task was merged (#220), pinned at its sign-off so that later specs may add
packages."""


def _git(*args: str) -> str:
    completed = run_command(["git", *args], cwd=ROOT)
    assert completed.returncode == 0, completed.stderr
    return completed.stdout


def _doc(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def test_at11_no_package_added() -> None:
    assert (
        _git("diff", "--stat", APPROVED, LAST, "--", "pyproject.toml", "uv.lock", "tool-versions.toml") == ""
    )


def test_at11_the_layout_names_the_new_parts() -> None:
    layout = _doc(".kiro/steering/structure.md")
    for part in (
        "advice/",
        "domains/registry.py",
        "`files.py`",
        "`home.py`",
        "`migrate.py`",
        "contracts/<domain>/",
    ):
        assert part in layout, part


def test_at11_the_docs_say_what_changed() -> None:
    assert "`lake/files.py`'s `Files`" in _doc(".kiro/steering/tech.md")
    readme = _doc("README.md")
    assert "`--home`" in readme
    assert "spec-mvp-app.md" in readme
    assert "`mvp-app`" in _doc(".kiro/steering/product.md")
