"""A player's leagues on S3: two writers adding leagues at once both keep theirs (mvp-leagues design C1;
mvp-online R3.2)."""

from __future__ import annotations

from pathlib import Path

from fantadamus.lake.s3_files import S3Files
from fantadamus.league.leagues import LeagueStore
from tests.aws_harness import BUCKET, aws


def test_two_writers_adding_leagues_at_once_both_keep_theirs() -> None:
    with aws() as client:
        one = LeagueStore(Path("league"), S3Files(client, BUCKET, "home/league"))
        two = LeagueStore(Path("league"), S3Files(client, BUCKET, "home/league"))
        one.name("user-1", "user-1", "Lega Uno")
        assert [league.name for league in two.leagues("user-1")] == ["Lega Uno"]  # their view is this version
        one.add("user-1", "Lega Due")
        two.add("user-1", "Lega Tre")  # a stale version: refused, read again and redone
        fresh = LeagueStore(Path("league"), S3Files(client, BUCKET, "home/league"))
        keys = {league.name: league.key for league in fresh.leagues("user-1")}
        assert keys == {"Lega Uno": "user-1", "Lega Due": "user-1--2", "Lega Tre": "user-1--3"}
