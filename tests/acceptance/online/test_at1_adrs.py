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


def test_at8_the_probes_result_names_each_site_read_from_aws() -> None:
    """ADR-0010's Result has the probe's date and names each site read from AWS (R5.2, AT-8). Until the probe
    it held a placeholder, and nothing was read from AWS (R5.1): the stack's default and the integration tests
    keep that."""
    text = (ADR / "0010-reading-approved-pages-from-aws.md").read_text(encoding="utf-8")
    result = text.split("## Result", 1)[1].split("\n## ", 1)[0]
    assert "To be added after the probe" not in result
    assert re.search(r"\*\*\d{4}-\d{2}-\d{2}, `make probe`", result)
    for host in ("www.fantacalcio-online.com", "www.fantacalcio.it", "en.wikipedia.org"):
        assert f"`{host}`" in result, host
