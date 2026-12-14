"""mvp-online AT-1 (R1.1 to R1.3): the decisions the code depends on are written and accepted by the owner
first."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ADR = Path(__file__).resolve().parents[3] / "docs" / "adr"
ACCEPTED = re.compile(r"^- \*\*Status:\*\* Accepted by the owner, \d{4}-\d{2}-\d{2}", re.M)


@pytest.mark.parametrize(
    "name",
    [
        "0002-iac-terraform.md",
        "0003-account-region-identity-platform.md",
        "0009-a-key-per-player.md",
        "0010-reading-approved-pages-from-aws.md",
    ],
)
def test_at1_each_decision_is_accepted(name: str) -> None:
    assert ACCEPTED.search((ADR / name).read_text(encoding="utf-8")), name


def test_at1_nothing_is_read_from_aws_before_the_probes_result() -> None:
    """ADR-0010 names no site to read from AWS until the probe's result is added (R5.1)."""
    text = (ADR / "0010-reading-approved-pages-from-aws.md").read_text(encoding="utf-8")
    result = text.split("## Result", 1)[1].split("\n## ", 1)[0]
    assert "To be added after the probe" in result
