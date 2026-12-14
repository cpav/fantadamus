"""mvp-online AT-3 (R3.1, R3.2; design C3): `Files` on S3 reads, writes, appends and lists as on disk, keeps
its prefix, and the stores keep both players' changes when two of them write at once."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest

from fantadamus.lake.files import ConflictError, LocalFiles, update
from fantadamus.lake.s3_files import S3Files
from fantadamus.league.squads import SquadPlayer, SquadStore
from tests.aws_harness import BUCKET, aws

AT = dt.datetime(2026, 12, 14, 12, tzinfo=dt.UTC)


def test_at3_the_four_operations_as_on_disk(tmp_path: Path) -> None:
    with aws() as client:
        for files in (S3Files(client, BUCKET, "home/decisions"), LocalFiles(tmp_path)):
            assert files.read("2026-12.jsonl") is None
            assert files.list("") == []
            files.append("2026-12.jsonl", '{"a": 1}')
            files.append("2026-12.jsonl", '{"b": 2}')
            files.write("notes/one.json", "{}\n")
            assert files.read("2026-12.jsonl") == '{"a": 1}\n{"b": 2}\n'
            assert files.list("") == ["2026-12.jsonl"]
            assert files.list("notes") == ["one.json"]
            with pytest.raises(ValueError, match="stays inside"):
                files.read("../league/owner.json")


def test_at3_each_store_keeps_to_its_prefix() -> None:
    with aws() as client:
        S3Files(client, BUCKET, "home/league").write("owner.json", "{}\n")
        keys = [item["Key"] for item in client.list_objects_v2(Bucket=BUCKET)["Contents"]]
        assert keys == ["home/league/owner.json"]
        assert S3Files(client, BUCKET, "home/decisions").read("owner.json") is None


def test_at3_a_stale_write_is_refused_and_an_update_redone() -> None:
    with aws() as client:
        one, two = S3Files(client, BUCKET, "home/league"), S3Files(client, BUCKET, "home/league")
        one.write("owner.json", "first\n")
        assert two.read("owner.json") == "first\n"
        one.write("owner.json", "second\n")
        with pytest.raises(ConflictError):
            two.write("owner.json", "lost\n")
        assert one.read("owner.json") == "second\n"
        assert update(two, "owner.json", lambda text: (text or "") + "kept\n") == "second\nkept\n"


def test_at3_two_players_squads_written_at_once_are_both_kept() -> None:
    with aws() as client:
        mine = SquadStore(Path("league"), S3Files(client, BUCKET, "home/league"))
        theirs = SquadStore(Path("league"), S3Files(client, BUCKET, "home/league"))
        mine.set("owner", "mine", [SquadPlayer(player_id=1, name="Alfa Uno", club="alfa", role="P")], at=AT)
        assert theirs.get("owner", "mine") is not None  # their view is now this version
        mine.set("owner", "rival", [SquadPlayer(player_id=2, name="Beta Due", club="beta", role="D")], at=AT)
        theirs.set(
            "owner", "third", [SquadPlayer(player_id=3, name="Gamma Tre", club="gamma", role="C")], at=AT
        )
        fresh = SquadStore(Path("league"), S3Files(client, BUCKET, "home/league"))
        assert all(fresh.get("owner", team) is not None for team in ("mine", "rival", "third"))
