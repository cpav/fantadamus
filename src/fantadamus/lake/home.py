"""One home: the folder that holds an installation's data, and every store built from it (mvp-app design C2).

The lake and each private file sit in their own folder under the home, as they always have: `lake/`, `league/`
(rules, squads, fielded lineups), `decisions/`, `collect/` (with `collect/robots/`), `reviews/`, `alerts/` and
`calibration/`. The command line and the server take `--home`; no module works out one folder from another's.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fantadamus.lake.alert_log import AlertLog
from fantadamus.lake.calibration_store import CalibrationStore
from fantadamus.lake.collect_log import CollectLog
from fantadamus.lake.decision_log import DecisionLog
from fantadamus.lake.duckdb_store import LakeStore
from fantadamus.lake.files import Files, LocalFiles
from fantadamus.lake.migrate import migrate
from fantadamus.lake.review_log import ReviewLog
from fantadamus.lake.s3_files import S3Files
from fantadamus.lake.s3_lake import LakeCopy
from fantadamus.league.fielded import FieldedStore
from fantadamus.league.leagues import LeagueStore
from fantadamus.league.rules import RulesStore
from fantadamus.league.squads import SquadStore

DEFAULT_HOME = Path("data/local")
"""The git-ignored home of a local installation, relative to the repository, where `uv --directory` runs."""
S3_CACHE = Path.home() / ".cache" / "fantadamus" / "s3"
"""Where the owner's commands keep their copy of a lake on S3."""
LAKE_WRITERS = frozenset({"collect", "rebuild", "serve"})
"""The commands that write the lake: the lake on S3 has one writer, the collector (mvp-online design C3)."""


class HomeError(Exception):
    """A home that can't be used as asked."""


@dataclass(frozen=True)
class S3Home:
    """A home on S3, `s3://<bucket>/<prefix>`; the prefix is `home` when none is given."""

    bucket: str
    prefix: str

    @classmethod
    def parse(cls, text: str) -> S3Home | None:
        if not text.startswith("s3://"):
            return None
        bucket, _, prefix = text.removeprefix("s3://").partition("/")
        return cls(bucket, prefix.strip("/") or "home")


def _s3_client() -> Any:
    import boto3  # here, not at the top: only an S3 home needs it, and it is slow to import

    from fantadamus.lake.s3_lake import S3_POOL

    return boto3.client("s3", config=S3_POOL)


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
    leagues: LeagueStore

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
            leagues=LeagueStore(league),
        )

    @classmethod
    def online(cls, client: Any, bucket: str, prefix: str, copy: LakeCopy) -> Stores:
        """Every store of a home on S3 (mvp-online design C3): each private folder an `S3Files` under the
        prefix, and the lake the local copy `LakeCopy` keeps, which DuckDB reads. A silver-only copy is only
        read (R4.8); one that lists bronze fetches the records its store opens (mvp-cold-start). The copy is
        already in the current layout: the owner's home was moved before it was brought up."""

        def at(folder: str) -> S3Files:
            return S3Files(client, bucket, f"{prefix.strip('/')}/{folder}")

        league = at("league")
        here = Path("online")  # the stores' own roots, for their messages; their files are on S3
        return cls(
            home=copy.local.parent,
            lake=LakeStore(
                copy.local, silver_only=copy.silver_only, records=copy if copy.bronze_listed else None
            ),
            rules=RulesStore(here / "league", league),
            squads=SquadStore(here / "league", league),
            fielded=FieldedStore(here / "league", league),
            decisions=DecisionLog(here / "decisions", at("decisions")),
            collect_log=CollectLog(here / "collect", at("collect")),
            robots=at("collect/robots"),
            reviews=ReviewLog(here / "reviews", at("reviews")),
            alerts=AlertLog(here / "alerts", at("alerts")),
            calibration=CalibrationStore(here / "calibration", at("calibration")),
            leagues=LeagueStore(here / "league", league),
        )


def open_home(text: str, command: str, client: Callable[[], Any] = _s3_client) -> Stores:
    """The stores of `--home`: a folder on disk, or `s3://<bucket>/<prefix>` with its lake copied here
    first."""
    online = S3Home.parse(text)
    if online is None:
        return Stores.at(Path(text))
    if command in LAKE_WRITERS:
        raise HomeError(
            f"`{command}` writes the lake, and the lake on S3 is written by the collector only"
            " (mvp-online design C3): run it on a local home"
        )
    s3 = client()
    copy = LakeCopy(
        s3, online.bucket, f"{online.prefix}/lake", S3_CACHE / online.bucket / online.prefix / "lake"
    )
    copy.refresh()
    return Stores.online(s3, online.bucket, online.prefix, copy)
