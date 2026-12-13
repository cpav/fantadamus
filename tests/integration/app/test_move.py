"""mvp-app P5 and AT-6 (R5.4; design C9): a home in the old layout is moved once, by itself, keeping every
file's bytes and a copy of the lake; a second run changes nothing; a home with both names is refused before
anything moves."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from fantadamus.lake.home import Stores
from fantadamus.lake.migrate import BACKUP, LAYOUT, MovedTwiceError

OLD = {
    "bronze/outlet_lineup/20261101T000000Z-aaaaaaaaaaaa.parquet": b"outlet one",
    "bronze/official_lineup/20261101T000000Z-bbbbbbbbbbbb.parquet": b"official one",
    "bronze/skeleton/20261001T000000Z-cccccccccccc.parquet": b"retired",
    "bronze/fixtures/20261101T000000Z-dddddddddddd.parquet": b"fixtures",
    "silver/odds/_table.json": b'{"columns": [], "rows_version": 1}',
    "silver/odds/2026-11.e0f9f45b5569.parquet": b"odds rows",
    "silver/outlet_views/2026-11.1234.parquet": b"outlet rows",
    "silver/lineup_views/2026-11.5678.parquet": b"views rows",
    "silver/team_seasons/2026-11.9abc.parquet": b"table rows",
    "silver/player_seasons.parquet": b"one file, the earlier layout",
    "silver/skeleton_players.parquet": b"retired",
    "silver/fixtures/2026-11.def0.parquet": b"fixtures rows",
}
NEW = {
    "bronze/outlet_lineups/20261101T000000Z-aaaaaaaaaaaa.parquet": b"outlet one",
    "bronze/official_lineups/20261101T000000Z-bbbbbbbbbbbb.parquet": b"official one",
    "bronze/fixtures/20261101T000000Z-dddddddddddd.parquet": b"fixtures",
    "silver/match_odds/_table.json": b'{"columns": [], "rows_version": 1}',
    "silver/match_odds/2026-11.e0f9f45b5569.parquet": b"odds rows",
    "silver/outlet_lineups/2026-11.1234.parquet": b"outlet rows",
    "silver/probable_lineups/2026-11.5678.parquet": b"views rows",
    "silver/team_season/2026-11.9abc.parquet": b"table rows",
    "silver/player_season.parquet": b"one file, the earlier layout",
    "silver/fixtures/2026-11.def0.parquet": b"fixtures rows",
}


def _write(root: Path, files: dict[str, bytes]) -> None:
    for name, data in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_bytes(data)


def _tree(root: Path) -> dict[str, bytes]:
    files = (path for path in root.rglob("*") if path.is_file())
    return {path.relative_to(root).as_posix(): path.read_bytes() for path in files}


def test_p5_an_old_home_is_moved_once_keeping_every_file(tmp_path: Path) -> None:
    _write(tmp_path / "lake", OLD)
    Stores.at(tmp_path)
    moved = _tree(tmp_path / "lake")
    assert json.loads(moved.pop(LAYOUT)) == {"version": 2}
    assert moved == NEW
    assert _tree(tmp_path / BACKUP) == OLD  # the lake as it was, beside it
    Stores.at(tmp_path)
    assert _tree(tmp_path / "lake") == {**NEW, LAYOUT: b'{"version": 2}\n'}


def test_p5_a_home_with_both_names_is_refused_before_anything_moves(tmp_path: Path) -> None:
    both = {**OLD, "silver/match_odds/2026-12.ffff.parquet": b"new odds rows"}
    _write(tmp_path / "lake", both)
    with pytest.raises(MovedTwiceError, match="silver/odds and silver/match_odds"):
        Stores.at(tmp_path)
    assert _tree(tmp_path / "lake") == both
    assert not (tmp_path / BACKUP).exists()


def test_p5_a_new_home_is_left_as_it_is(tmp_path: Path) -> None:
    Stores.at(tmp_path / "new")
    assert not (tmp_path / "new").exists()
