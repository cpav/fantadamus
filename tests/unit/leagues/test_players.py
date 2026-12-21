"""A player's name can't be taken for a league's key, and the alert run counts each player once, whatever
leagues they keep (mvp-leagues design C1; R1.2)."""

from __future__ import annotations

from pathlib import Path

import pytest
from scripts.tools import keys

from fantadamus.cli.lambda_collect import _players
from fantadamus.league.squads import MINE
from tests.leagues_data import AT, squad
from tests.xy_harness import harness_stores


@pytest.mark.parametrize("name", ["riccardo--2", "a--b", "x" * 37, "Owner", "_owner"])
def test_a_name_a_league_key_could_be_mistaken_for_is_refused(
    name: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    hashes = tmp_path / "keys.json"
    assert keys.main([name, "--file", str(hashes)]) == 1
    assert not hashes.exists()
    assert "marks a league's key" in capsys.readouterr().err


def test_a_players_name_is_still_taken(tmp_path: Path) -> None:
    hashes = tmp_path / "keys.json"
    assert keys.main(["user-1", "--file", str(hashes)]) == 0
    assert hashes.exists()


def test_the_alert_run_counts_each_player_once(tmp_path: Path) -> None:
    from fantadamus.lake.duckdb_store import LakeStore

    stores = harness_stores(LakeStore(tmp_path))
    for key in ("user-1", "user-1--2", "user-2"):
        stores.squads.set(key, MINE, squad(1, 2), at=AT)
    assert _players(stores) == ["user-1", "user-2"]
