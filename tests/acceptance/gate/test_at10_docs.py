"""mvp-gate AT-10 (R6.2, R7.3, R7.4): the docs name what the spec changed, from the names the code uses, and
the spec adds no dependency (design C8)."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def test_at10_the_docs_name_the_thorough_run_and_the_counts() -> None:
    quality = (ROOT / ".kiro" / "steering" / "quality.md").read_text(encoding="utf-8")
    for name in ("make check-thorough", "hypothesis_disk_examples", "disk_bound", "PART=engine"):
        assert name in quality, name
    assert "sqlfluff" not in quality.split("| Lint |", 1)[1].split("\n", 1)[0]
    adr = (ROOT / "docs" / "adr" / "0001-tool-choices.md").read_text(encoding="utf-8")
    assert "sqlfluff" in adr.split("## Amendments", 1)[1]
