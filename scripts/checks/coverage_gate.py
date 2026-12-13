"""Fail when line or branch coverage of src/ and scripts/ is below its threshold (R8.1 to R8.3).

The tests write their coverage in parts, `.coverage.<part>`: `all` on the owner's Mac, one per part of the
tests in CI (mvp-split-ci design C4). This check adds up the parts it is told, names one that is missing,
writes `.coverage` and coverage.json, prints the terminal report, and compares the totals with
config/thresholds.toml.

Usage: python -m scripts.checks.coverage_gate [--parts <part> [<part> ...]]"""

from __future__ import annotations

import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

from coverage import Coverage
from coverage.exceptions import CoverageException

from scripts.checks import thresholds
from scripts.checks._common import CheckResult, report

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT / "coverage.json"


def _percent(covered: int, total: int) -> float:
    return 100.0 if total == 0 else 100.0 * covered / total


def evaluate(totals: Mapping[str, int], line_min: float, branch_min: float) -> CheckResult:
    """Compare line and branch coverage with their minimums, separately."""
    line = _percent(totals["covered_lines"], totals["num_statements"])
    branch = _percent(totals["covered_branches"], totals["num_branches"])
    failures = []
    if line < line_min:
        failures.append(f"line coverage {line:.1f}% < {line_min:g}%")
    if branch < branch_min:
        failures.append(f"branch coverage {branch:.1f}% < {branch_min:g}%")
    if failures:
        return CheckResult("coverage", ok=False, message="; ".join(failures))
    return CheckResult("coverage", ok=True, message=f"lines {line:.1f}%, branches {branch:.1f}%")


def read_totals(path: Path = REPORT) -> dict[str, int]:
    totals = json.loads(path.read_text(encoding="utf-8"))["totals"]
    keys = ("covered_lines", "num_statements", "covered_branches", "num_branches")
    return {key: int(totals[key]) for key in keys}


def _minimum(name: str) -> float:
    value = thresholds.load_current()[name]["value"]
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise TypeError(f"{name} must be a number, got {value!r}")
    return float(value)


def check(path: Path = REPORT) -> CheckResult:
    if not path.exists():
        missing = f"{path.name} not found; run the tests with coverage first"
        return CheckResult("coverage", ok=False, message=missing)
    return evaluate(read_totals(path), _minimum("coverage_line"), _minimum("coverage_branch"))


def run(parts: Sequence[str], root: Path = ROOT) -> CheckResult:
    """Add up the parts' data, write the reports, and gate on the totals."""
    missing = [part for part in parts if not (root / f".coverage.{part}").exists()]
    if missing:
        return CheckResult(
            "coverage", ok=False, message=f"no coverage from {', '.join(missing)}: did its tests run?"
        )
    (root / ".coverage").unlink(missing_ok=True)
    coverage = Coverage(data_file=str(root / ".coverage"), config_file=str(root / "pyproject.toml"))
    try:
        coverage.combine([str(root / f".coverage.{part}") for part in parts], keep=True)
        coverage.save()
        coverage.json_report(outfile=str(root / "coverage.json"))
        coverage.report()
    except CoverageException as error:
        return CheckResult("coverage", ok=False, message=f"coverage couldn't add up its parts: {error}")
    return check(root / "coverage.json")


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:  # coverage.json as the tests last left it, as before the parts
        return report(check())
    if len(args) < 2 or args[0] != "--parts":
        print("usage: python -m scripts.checks.coverage_gate [--parts <part> [<part> ...]]", file=sys.stderr)
        return 2
    return report(run(args[1:]))


if __name__ == "__main__":
    raise SystemExit(main())
