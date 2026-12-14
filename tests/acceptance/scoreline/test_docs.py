"""mvp-scoreline AT-9 (R5.1, R5.2): no new dependency, service or account; the method, the answer formats
and `product.md` say what the approved values mean. That the method marks them with their date is checked by
`tests/unit/test_repo_hygiene.py::test_method_marks_each_calibrated_value`; that the owner's lake answers the
same with the values at 0, by `tests/real_lake.py --compare --fields` in task 5's report."""

from __future__ import annotations

import ast
import sys
from pathlib import Path

from fantadamus.engine import constants

ROOT = Path(__file__).resolve().parents[3]
SLICE = [
    "src/fantadamus/cli/__main__.py",
    "src/fantadamus/contracts/ratings/__init__.py",
    "src/fantadamus/domains/cards.py",
    "src/fantadamus/domains/raters.py",
    "src/fantadamus/domains/ratings/silver.py",
    "src/fantadamus/domains/recalibration.py",
    "src/fantadamus/engine/constants.py",
    "src/fantadamus/engine/keepers.py",
    "src/fantadamus/engine/outfield.py",
    "src/fantadamus/engine/recalibrate.py",
    "src/fantadamus/engine/simulate.py",
    "src/fantadamus/advice/advisor.py",
    "src/fantadamus/advice/calibrate.py",
    "src/fantadamus/mcp/tools/compare.py",
    "src/fantadamus/mcp/tools/outlook.py",
    "src/fantadamus/web/collector.py",
    "src/fantadamus/web/readers/fco_ratings.py",
]
"""The product modules this slice changed."""


def _imports(module: Path) -> set[str]:
    tree = ast.parse(module.read_text(encoding="utf-8"))
    found = {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
    found |= {
        node.module
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module and node.level == 0
    }
    return {name.split(".")[0] for name in found}


def test_at9_no_new_dependency() -> None:
    """Every module the slice changed imports the standard library, the stack it had, and itself."""
    allowed = set(sys.stdlib_module_names) | {"pydantic", "mcp", "duckdb", "selectolax", "fantadamus"}
    for module in SLICE:
        assert _imports(ROOT / module) <= allowed, (module, _imports(ROOT / module) - allowed)


def _section(text: str, start: str, end: str) -> str:
    return " ".join(text.split(start, 1)[1].split(end, 1)[0].split())


def test_at9_the_method_has_the_values() -> None:
    """§A4 gives the defenders' values as the code has them, and says the other roles keep the fixture term;
    §A6 keeps `KEEPER_BETA` at its start; §A7 has the vote follow the drawn score."""
    method = (ROOT / "docs" / "method.md").read_text(encoding="utf-8")
    vote = _section(method, "**Expected vote.**", "**Expected goals and assists.**")
    for part in (
        f"c = {constants.CONCEDED_VOTE_D:.3f}",
        f"s = {constants.SCORED_VOTE_D:.3f}",
        "`CONCEDED_VOTE_D`",
        "`SCORED_VOTE_D`",
        "measured from his club's usual",
        "midfielders and forwards",
        f"+ {constants.FIXTURE_EFFECT} \u00d7 (P(win) \u2212 P(loss))",
    ):
        assert part in vote, part
    keepers = _section(method, "## A6. Keepers", "## A7.")
    assert f"β ≈ {constants.KEEPER_BETA} *(start)*" in keepers
    assert "refitted" in keepers
    simulation = _section(method, "## A7.", "## A8.")
    assert "the vote follows the drawn score" in simulation


def test_at9_the_answers_say_it() -> None:
    """The answer formats show a defender's fixture line and the card's defence line; `product.md` gives the
    measured figure in place of the old guess."""
    formats = (ROOT / "docs" / "answer-formats.md").read_text(encoding="utf-8")
    player = formats.split("## 4. One player", 1)[1].split("## 5. The match card", 1)[0]
    card = formats.split("## 5. The match card", 1)[1].split("### The round overview", 1)[0]
    assert "Fixture: \u22120.27 on his rating" in player
    assert "Defence:" in card
    product = (ROOT / ".kiro" / "steering" / "product.md").read_text(encoding="utf-8")
    assert "the owner's estimate; to be measured" not in product
    assert "about ±0.6" in product
