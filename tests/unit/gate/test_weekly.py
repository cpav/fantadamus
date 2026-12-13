"""mvp-gate task 3 (R3.3, decision 2): the weekly workflow runs the thorough set beside the audit, with CI's
own pinned steps and read-only permissions (design C4)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[3]


def _workflow(name: str) -> dict[Any, Any]:
    loaded: dict[Any, Any] = yaml.safe_load(
        (ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8")
    )
    return loaded


def test_the_weekly_workflow_runs_the_thorough_set() -> None:
    weekly = _workflow("audit.yml")
    assert weekly[True]["schedule"]  # `on:` reads as True in YAML 1.1
    thorough = weekly["jobs"]["thorough"]
    assert [step.get("run") for step in thorough["steps"]][-1] == "make check-thorough"
    assert thorough["timeout-minutes"] == 10  # the limit every job keeps (tests/unit/test_ci_workflow.py)
    assert weekly["permissions"] == {"contents": "read"}
    # The gate's set-up, as its `static` job has it (mvp-split-ci task 3: `check` adds up the coverage now).
    ci_steps = [step.get("uses") for step in _workflow("ci.yml")["jobs"]["static"]["steps"] if "uses" in step]
    assert [step.get("uses") for step in thorough["steps"] if "uses" in step] == ci_steps
