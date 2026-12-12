"""mvp-gate AT-6 (R3.6, R6.2): the gate's two example counts are thresholds that the ratchet keeps from
falling: `hypothesis_ci_examples` at 500 for every pure property test, and `hypothesis_disk_examples` at 100
for the disk-bound ones in the pull-request gate (design C3)."""

from __future__ import annotations

from scripts.checks import thresholds


def test_at6_neither_count_can_fall() -> None:
    current = thresholds.load_current()
    assert current["hypothesis_ci_examples"] == {"value": 500, "direction": "up"}
    assert current["hypothesis_disk_examples"] == {"value": 100, "direction": "up"}
    lowered = {
        **current,
        "hypothesis_ci_examples": {"value": 499, "direction": "up"},
        "hypothesis_disk_examples": {"value": 99, "direction": "up"},
    }
    issues = thresholds.compare(current, lowered)
    assert any(issue.startswith("hypothesis_ci_examples weakened") for issue in issues)
    assert any(issue.startswith("hypothesis_disk_examples weakened") for issue in issues)
    assert not thresholds.compare(current, current)
