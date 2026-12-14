"""mvp-app AT-8 (R7.1, R7.2; design C10, C11): each copy and leftover is gone, and a test finds it again where
it can; the card names `p_scores_in_match`, and the prompt and the answer formats say so."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from fantadamus.domains import cards
from fantadamus.domains.fixtures import gold as fixtures
from fantadamus.domains.season import gold as season
from fantadamus.engine import simulate

SRC = Path(__file__).resolve().parents[3] / "src" / "fantadamus"
DOCS = SRC.parents[1] / "docs"


def _modules_with(pattern: str) -> list[str]:
    """Every module under `src/fantadamus` whose text matches `pattern`, by its path there."""
    found = re.compile(pattern)
    return sorted(
        path.relative_to(SRC).as_posix()
        for path in SRC.rglob("*.py")
        if found.search(path.read_text("utf-8"))
    )


@pytest.mark.parametrize(
    ("what", "pattern", "only"),
    [
        ("Rome's time zone", r'ZoneInfo\("Europe/Rome"\)', ["core/time.py"]),
        ("the English month names", r'"January",', ["core/time.py"]),
        ("the Italian month names", r'"gennaio",', ["core/time.py"]),
        ("the four roles", r'"P", "D", "C", "A"', ["core/roles.py"]),
        ("the role words", r'"P": "keeper"', ["core/roles.py"]),
        ("a match by surname", r"\bsame_surname\(", ["domains/players/resolve.py"]),
        ("a refresh item's collector note", r'update=\{"collector"', ["advice/facts.py"]),
        ("a contract's first message", r"errors\(\)\[0\]", ["web/readers/__init__.py"]),
        ("a page's title", r'\.find\("title"\)', ["web/readers/__init__.py"]),
        ("the likeliest scorers' ranking", r"\[:SCORERS", ["advice/facts.py"]),
        ("a keeper's unknown goals conceded", r"conceded aren't known: an average", ["advice/advisor.py"]),
        ("a match to a player by surname, said", r"by surname\.\"", ["advice/advisor.py"]),
    ],
)
def test_at8_written_once(what: str, pattern: str, only: list[str]) -> None:
    assert _modules_with(pattern) == only, what


def test_at8_a_squads_names_resolve_in_one_place() -> None:
    assert _modules_with(r"\bresolve_all\(") == [
        "advice/advisor.py",
        "advice/lineup.py",
        "domains/players/resolve.py",
        "league/fielded.py",
        "league/squads.py",
    ]
    assert _modules_with(r"for name in names:\n\s+resolution = resolve\(") == []


def test_at8_the_leftovers_are_gone() -> None:
    assert not hasattr(season, "player_form")
    assert not hasattr(simulate, "draw_rounds")
    assert not hasattr(simulate, "recommended")
    assert fixtures.finished_round.__module__ == "fantadamus.domains.fixtures.gold"
    assert _modules_with(r"SCORERS_SHOWN") == []


def test_at8_the_card_names_its_chance_p_scores_in_match() -> None:
    for model in (cards.CardPlayer, cards.Scorer):
        assert "p_scores_in_match" in model.model_fields
        assert "p_scores" not in model.model_fields
    for doc in ("agent-prompt.md", "answer-formats.md"):
        assert "p_scores_in_match" in (DOCS / doc).read_text("utf-8"), doc
