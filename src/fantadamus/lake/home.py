"""One home: the folder that holds an installation's data, and every store built from it (mvp-app design C2).

The lake and each private file sit in their own folder under the home, as they always have: `lake/`, `league/`
(rules, squads, fielded lineups), `decisions/`, `collect/` (with `collect/robots/`), `reviews/`, `alerts/` and
`calibration/`. The command line and the server take `--home`; no module works out one folder from another's.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from fantadamus.lake.alert_log import AlertLog
from fantadamus.lake.calibration_store import CalibrationStore
from fantadamus.lake.collect_log import CollectLog
from fantadamus.lake.decision_log import DecisionLog
from fantadamus.lake.duckdb_store import LakeStore
from fantadamus.lake.files import Files, LocalFiles
from fantadamus.lake.migrate import migrate
from fantadamus.lake.review_log import ReviewLog
from fantadamus.league.fielded import FieldedStore
from fantadamus.league.rules import RulesStore
from fantadamus.league.squads import SquadStore

DEFAULT_HOME = Path("data/local")
"""The git-ignored home of a local installation, relative to the repository, where `uv --directory` runs."""


@dataclass(frozen=True)
class Stores:
    """Every store of one home."""

    home: Path
    lake: LakeStore
    rules: RulesStore
    squads: SquadStore
    fielded: FieldedStore
    decisions: DecisionLog
    collect_log: CollectLog
    robots: Files
    reviews: ReviewLog
    alerts: AlertLog
    calibration: CalibrationStore

    @classmethod
    def at(cls, home: Path) -> Stores:
        """Every store of `home`, its lake moved to one name per fact first if it's in the old layout."""
        migrate(home / "lake")
        league = home / "league"
        return cls(
            home=home,
            lake=LakeStore(home / "lake"),
            rules=RulesStore(league),
            squads=SquadStore(league),
            fielded=FieldedStore(league),
            decisions=DecisionLog(home / "decisions"),
            collect_log=CollectLog(home / "collect"),
            robots=LocalFiles(home / "collect" / "robots"),
            reviews=ReviewLog(home / "reviews"),
            alerts=AlertLog(home / "alerts"),
            calibration=CalibrationStore(home / "calibration"),
        )
