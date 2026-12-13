"""One name per fact, and a home moved to it once (mvp-app design C9; R5.4).

Until `mvp-app`, a fact could have three names: its own, its bronze folder's and its table's. Now a domain's
bronze folder and table take one name. The first time `Stores.at` opens a home whose lake has an old name, it
copies the lake beside it (`lake.before-mvp-app/`), renames the folders and files keeping every file's bytes,
removes the retired walking skeleton, and writes `layout.json`. A silver table's files are named by month and
its `_table.json` doesn't name it, so moving a table is a rename, not a rebuild. Before anything moves, every
rename is checked: a home that already has both names is refused, and left as it was."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

LAYOUT = "layout.json"
VERSION = 2
BACKUP = "lake.before-mvp-app"
"""Beside the lake, in the home: the lake as it was before the move."""

BRONZE = {"outlet_lineup": "outlet_lineups", "official_lineup": "official_lineups"}
TABLES = {
    "odds": "match_odds",
    "lineup_views": "probable_lineups",
    "outlet_views": "outlet_lineups",
    "player_seasons": "player_season",
    "team_seasons": "team_season",
}
"""Each renamed table, old to new: the collection log's runs from before name the old ones."""
RETIRED = ("bronze/skeleton", "silver/skeleton_players.parquet")
"""The walking skeleton, retired on 2026-10-31."""


class MovedTwiceError(RuntimeError):
    """A lake that has both an old name and its new one: the move can't know which to keep."""


def _moves(lake: Path) -> list[tuple[Path, Path]]:
    found = [(lake / "bronze" / old, lake / "bronze" / new) for old, new in BRONZE.items()]
    for old, new in TABLES.items():
        found.append((lake / "silver" / old, lake / "silver" / new))
        # A table still in the earlier layout, one file (mvp-store).
        found.append((lake / "silver" / f"{old}.parquet", lake / "silver" / f"{new}.parquet"))
    return [(old, new) for old, new in found if old.exists()]


def _in(path: Path, lake: Path) -> str:
    return path.relative_to(lake).as_posix()


def migrate(lake: Path) -> bool:
    """Move the lake under `lake` to one name per fact, once; whether it moved anything."""
    if not lake.is_dir() or (lake / LAYOUT).exists():
        return False
    moves = _moves(lake)
    retired = [lake / name for name in RETIRED if (lake / name).exists()]
    clashes = [(old, new) for old, new in moves if new.exists()]
    if clashes:
        named = ", ".join(f"{_in(old, lake)} and {_in(new, lake)}" for old, new in clashes)
        raise MovedTwiceError(f"the lake has both {named}: move one by hand, then start again")
    if moves or retired:
        backup = lake.parent / BACKUP
        if not backup.exists():
            shutil.copytree(lake, backup)
    for old, new in moves:
        old.rename(new)
    for path in retired:
        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink()
    (lake / LAYOUT).write_text(json.dumps({"version": VERSION}) + "\n", encoding="utf-8")
    return bool(moves or retired)


def current_table(name: str) -> str:
    """A table's name now, from a name a log wrote before the move."""
    return TABLES.get(name, name)
