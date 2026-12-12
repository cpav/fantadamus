"""mvp-gate AT-3 (R2.1): the mutation set's selection runs the two pure test files that, with `mvp-fixes`
AT-7, catch eight of Phase 2's survivors in the review's code (design C2). The chances an override's advice
keeps (R2.2) are tested in `tests/unit/review/test_advice.py`, which the selection already runs."""

from __future__ import annotations

import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def test_at3_the_two_files_are_in_the_selection() -> None:
    mutmut = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["mutmut"]
    selection = set(mutmut["pytest_add_cli_args_test_selection"])
    assert {"tests/property/fixes/test_record.py", "tests/unit/fixes/test_review_log.py"} <= selection
    assert "tests/unit/review" in selection
