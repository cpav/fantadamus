"""mvp-online R10.4 (design C8): the docs say what runs where: the decisions taken, `infra/` built, the
owner's commands, the delivery order, and `engineering-foundation`'s AWS tasks closed here, the first deploy
included."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def _doc(path: str) -> str:
    return " ".join((ROOT / path).read_text(encoding="utf-8").split())


def test_at11_the_steering_has_the_decisions() -> None:
    tech = _doc(".kiro/steering/tech.md")
    assert "pending ADR-0002" not in tech
    assert "pending ADR-0003" not in tech
    for named in ("ADR-0002", "ADR-0003", "ADR-0009", "custom connector", "`S3Files`"):
        assert named in tech, named
    structure = _doc(".kiro/steering/structure.md")
    infra = re.search(r"infra/ +([^|]+?) bootstrap/", structure)
    assert infra is not None
    assert "(later" not in infra.group(1)
    assert "`make deploy`" in structure
    assert "`mvp-online`" in _doc(".kiro/steering/product.md")


def test_at11_the_readme_has_the_owners_commands() -> None:
    readme = _doc("README.md")
    for command in (
        "`make bootstrap`",
        "`make deploy`",
        "`make key USER=<player>`",
        "`make probe`",
        "serve --http",
    ):
        assert command in readme, command


def test_at11_engineering_foundations_aws_tasks_are_closed() -> None:
    """Tasks 10 to 12 closed with the spec; 16, the first deploy, once it was run (2026-12-15)."""
    tasks = (ROOT / ".kiro" / "specs" / "engineering-foundation" / "tasks.md").read_text(encoding="utf-8")
    for task in ("10", "11", "12", "16"):
        assert f"- [x] {task}. " in tasks, task
