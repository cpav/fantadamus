"""mvp-submissions AT-10 (R4.5): the docs say how a submission is stored online, and the wait they give is the
endpoint's."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from fantadamus.mcp import endpoint

ROOT = Path(__file__).resolve().parents[3]


def _said(path: str, start: str = "", end: str | None = None) -> str:
    """A document, or its part from `start` to `end`, on one line."""
    text = (ROOT / path).read_text(encoding="utf-8")
    part = text[text.index(start) :]
    return re.sub(r"\s+", " ", part[: part.index(end, 1)] if end else part)


@pytest.mark.parametrize(
    ("path", "start", "end", "says"),
    [
        (
            ".kiro/specs/mvp-online/design.md",
            "### C3.",
            "### C4.",
            "hands each submission to the collector",
        ),
        (".kiro/specs/mvp-online/design.md", "### C5.", "### C6.", '`{"submit": {…}}`'),
        (".kiro/steering/tech.md", "| Submission |", "| Bronze |", "handed to the collection Lambda"),
        ("docs/player-setup.md", "", None, "busy and didn't store"),
    ],
)
def test_at10_the_docs_say_how_a_submission_is_stored(
    path: str, start: str, end: str | None, says: str
) -> None:
    assert says in _said(path, start, end)


def test_at10_the_wait_is_the_endpoints() -> None:
    wait, limit = f"{endpoint.BUSY_WAIT:.0f}", f"{endpoint.HAND_OVER_LIMIT:.0f}"
    assert f"up to {wait} seconds" in _said(
        ".kiro/specs/mvp-submissions/requirements.md", "- **R2.1**", "- **R2.2**"
    )
    budget = _said(".kiro/specs/mvp-submissions/design.md", "## The time budget", "## Error handling")
    assert f"waits up to {wait} seconds" in budget
    assert f"{limit} seconds in all" in budget
