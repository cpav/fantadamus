"""The review log: every lineup review, appended privately, one JSON line each (mvp-review design C7; R4.1).

One file per month under the home's `reviews/` (`lake/home.py`). A review names a team's real lineup, so the
log never reaches the repository. Lines are only ever appended; a later review of the same round and team
takes over in the record, and the earlier one stays."""

from __future__ import annotations

from pathlib import Path

from fantadamus.domains.review import LoggedReview
from fantadamus.lake.files import Files, JsonlLog, LocalFiles


class ReviewLog:
    def __init__(self, root: Path, files: Files | None = None) -> None:
        self.root = root
        self._log = JsonlLog(files or LocalFiles(root), LoggedReview, lambda review: review.logged_at)

    def append(self, review: LoggedReview) -> Path:
        return self.root / self._log.append(review)

    def read(self) -> list[LoggedReview]:
        return self._log.read()
