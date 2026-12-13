"""Each scored round's report and its calibration set, by round number, and the last recalibration proposal,
under the home's `calibration/` (`lake/home.py`)."""

from __future__ import annotations

import re
from pathlib import Path

from fantadamus.domains.calibration import CalibrationSet, RoundReport
from fantadamus.domains.recalibration import Proposal
from fantadamus.lake.files import Files, LocalFiles

_REPORT = re.compile(r"round-(\d+)\.json")
_SET = re.compile(r"round-(\d+)\.set\.json")


class CalibrationStore:
    """One report and one set per round, derived and so recomputable: they aren't part of the decision log."""

    def __init__(self, root: Path, files: Files | None = None) -> None:
        self.root = root
        self.files = files or LocalFiles(root)

    def get(self, round: int) -> RoundReport | None:
        text = self.files.read(f"round-{round}.json")
        return None if text is None else RoundReport.model_validate_json(text)

    def set(self, report: RoundReport) -> None:
        self.files.write(f"round-{report.round}.json", report.model_dump_json(indent=2) + "\n")

    def calibration_set(self, round: int) -> CalibrationSet | None:
        text = self.files.read(f"round-{round}.set.json")
        return None if text is None else CalibrationSet.model_validate_json(text)

    def keep_set(self, kept: CalibrationSet) -> None:
        """Kept compact: it's for a fit to read, not for reading."""
        self.files.write(f"round-{kept.round}.set.json", kept.model_dump_json() + "\n")

    def set_rounds(self) -> list[int]:
        """The rounds with a calibration set stored, in order."""
        found = (_SET.fullmatch(name) for name in self.files.list(""))
        return sorted(int(match[1]) for match in found if match)

    def proposal(self) -> Proposal | None:
        """The last recalibration proposal (mvp-recalibrate C8)."""
        text = self.files.read("proposal.json")
        return None if text is None else Proposal.model_validate_json(text)

    def keep_proposal(self, proposal: Proposal) -> None:
        self.files.write("proposal.json", proposal.model_dump_json(indent=2) + "\n")

    def latest(self) -> RoundReport | None:
        rounds = [int(found[1]) for name in self.files.list("") if (found := _REPORT.fullmatch(name))]
        return self.get(max(rounds)) if rounds else None
