"""mvp-online R3.3, R3.5 (design C3): a home on S3 for the owner's commands: its private files on S3, its lake
a copy refreshed from S3, and no command but the collector writing that lake."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest

from fantadamus.cli import __main__ as cli
from fantadamus.lake import home
from fantadamus.lake.home import HomeError, S3Home, open_home
from fantadamus.lake.s3_lake import MARKER
from fantadamus.league.squads import SquadPlayer
from tests.aws_harness import BUCKET, aws

AT = dt.datetime(2026, 12, 14, 12, tzinfo=dt.UTC)


def test_an_s3_home_is_named_by_its_address() -> None:
    assert S3Home.parse(f"s3://{BUCKET}/home") == S3Home(BUCKET, "home")
    assert S3Home.parse(f"s3://{BUCKET}") == S3Home(BUCKET, "home")
    assert S3Home.parse("data/local") is None


def test_its_private_files_are_on_s3_and_its_lake_a_fresh_copy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(home, "S3_CACHE", tmp_path / "cache")
    with aws() as client:
        client.put_object(Bucket=BUCKET, Key="home/lake/layout.json", Body=b'{"version": 2}\n')
        client.put_object(Bucket=BUCKET, Key=f"home/lake/{MARKER}", Body=b'{"written": 1}')
        stores = open_home(f"s3://{BUCKET}/home", "calibrate", client=lambda: client)
        assert (stores.lake.root / "layout.json").read_bytes() == b'{"version": 2}\n'
        stores.squads.set(
            "owner", "mine", [SquadPlayer(player_id=1, name="Alfa Uno", club="alfa", role="P")], at=AT
        )
        keys = [
            item["Key"] for item in client.list_objects_v2(Bucket=BUCKET, Prefix="home/league/")["Contents"]
        ]
        assert keys == ["home/league/owner-squads.json"]


@pytest.mark.parametrize("command", ["collect", "rebuild", "serve"])
def test_no_command_but_the_collector_writes_the_lake_on_s3(command: str) -> None:
    with pytest.raises(HomeError, match="written by the collector only"):
        open_home(f"s3://{BUCKET}/home", command, client=lambda: None)


def test_the_command_line_says_so(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit, match="written by the collector only"):
        cli.main(["rebuild", "--home", f"s3://{BUCKET}/home"])
