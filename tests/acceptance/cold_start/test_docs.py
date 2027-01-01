"""mvp-cold-start AT-9 (R4.5): the docs say what each Lambda copies of the lake."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]


def _said(path: str, start: str, end: str) -> str:
    """A document's part from `start` to `end`, on one line."""
    text = (ROOT / path).read_text(encoding="utf-8")
    part = text[text.index(start) :]
    return re.sub(r"\s+", " ", part[: part.index(end, 1)])


@pytest.mark.parametrize(
    ("path", "start", "end", "says"),
    [
        (".kiro/specs/mvp-online/design.md", "### C3.", "### C4.", "the endpoint copies `silver/` only"),
        (
            ".kiro/specs/mvp-online/design.md",
            "### C5.",
            "### C6.",
            "Now it lists `bronze/`, and fetches a record only",
        ),
        (".kiro/specs/mvp-online/design.md", "| S3 |", "| SNS", "about 220,000 since `mvp-cold-start`"),
        (".kiro/steering/tech.md", "| Storage |", "| Approved", "copies `silver/` and only lists `bronze/`"),
        (".kiro/steering/tech.md", "| Storage |", "| Approved", "The endpoint copies `silver/` alone"),
    ],
)
def test_at9_the_docs_say_what_each_lambda_copies(path: str, start: str, end: str, says: str) -> None:
    assert says in _said(path, start, end)
