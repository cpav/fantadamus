"""The one-off split of a player's two leagues (mvp-leagues design C8; R5.3, R5.4), on a versioned bucket in
moto: the friend's case in small, synthetic."""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

import pytest
from scripts.tools import restore_league

from fantadamus.advice.leagues import Chosen, which
from fantadamus.lake.alert_log import AlertLine, AlertLog
from fantadamus.lake.decision_log import Decision, DecisionLog
from fantadamus.lake.s3_files import S3Files
from fantadamus.league.leagues import LeagueStore
from fantadamus.league.rules import RulesStore, StoredRules
from fantadamus.league.squads import MINE, SquadStore, StoredSquad
from tests.alerts_data import a_call
from tests.aws_harness import BUCKET, aws
from tests.leagues_data import AT, RULES, rules_with, squad

LATER = AT + dt.timedelta(days=4)
FIRST, SECOND = RULES, rules_with(goal=4.0)


def _squads_text(ids: range, at: dt.datetime) -> str:
    own = StoredSquad(team=MINE, saved_at=at, players=squad(*ids))
    return '{"teams": {"mine": ' + own.model_dump_json() + "}}\n"


def _decision(rules: StoredRules) -> Decision:
    return Decision(
        kind="lineup", as_of=AT, logged_at=AT, user="friend", round=16, players=[], rules=rules,
        content_hashes=[], team=MINE,
    )  # fmt: skip


def _home(client: Any, told_second: int = 0) -> S3Files:
    """The first league stored, then replaced by the second as it was before leagues existed: its rules kept
    under their time, its squad only in the bucket's earlier version."""
    client.put_bucket_versioning(Bucket=BUCKET, VersioningConfiguration={"Status": "Enabled"})
    files = S3Files(client, BUCKET, "home/league")
    rules = RulesStore(Path("league"), files)
    first = rules.set("friend", FIRST, at=AT)
    files.write("friend-squads.json", _squads_text(range(1, 26), AT))
    second = rules.set("friend", SECOND, at=LATER)
    files.write("friend-squads.json", _squads_text(range(24, 49), LATER))
    decisions = DecisionLog(Path("decisions"), S3Files(client, BUCKET, "home/decisions"))
    for stored in [first] * 4 + [second] * told_second:
        decisions.append(_decision(stored))
    alerts = AlertLog(Path("alerts"), S3Files(client, BUCKET, "home/alerts"))
    alerts.append(AlertLine(kind="alert", logged_at=AT, user="friend", team=MINE, round=16, call=a_call()))
    return files


def _versions(client: Any) -> int:
    return len(client.list_object_versions(Bucket=BUCKET, Prefix="home/").get("Versions", []))


def test_the_dry_run_prints_counts_and_writes_nothing(capsys: pytest.CaptureFixture[str]) -> None:
    with aws() as client:
        _home(client)
        before = _versions(client)
        assert restore_league.run(client, BUCKET, "friend", "Lega A", "Lega B", write_it=False) == 0
        assert _versions(client) == before
    out = capsys.readouterr().out
    assert "own squad of 25, 4 logged answers and 1 alert lines with it -> friend\n" in out
    assert "own squad of 25, 0 logged answers and 0 alert lines with it -> friend--2\n" in out
    assert "Nothing written" in out


def test_the_split_keeps_both_leagues_and_deletes_nothing(capsys: pytest.CaptureFixture[str]) -> None:
    with aws() as client:
        files = _home(client)
        before = _versions(client)
        assert restore_league.run(client, BUCKET, "friend", "Lega A", "Lega B", write_it=True) == 0
        rules, squads = RulesStore(Path("league"), files), SquadStore(Path("league"), files)
        first, second = rules.get("friend"), rules.get("friend--2")
        assert first is not None
        assert second is not None
        assert (first.rules, first.saved_at, second.rules, second.saved_at) == (FIRST, AT, SECOND, LATER)
        mine, other = squads.get("friend"), squads.get("friend--2")
        assert mine is not None
        assert other is not None
        assert {player.player_id for player in mine.players} == set(range(1, 26))
        assert {player.player_id for player in other.players} == set(range(24, 49))
        leagues = LeagueStore(Path("league"), files)
        assert which(leagues, "friend", "lega b") == Chosen("friend--2", "Lega B", several=True)
        assert which(leagues, "friend", "Lega A") == Chosen("friend", "Lega A", several=True)
        assert _versions(client) > before  # every earlier version kept
        assert f"friend-squads.{LATER:%Y%m%dT%H%M%S%fZ}.json" in files.list("")
        listed = files.list("")
        assert restore_league.run(client, BUCKET, "friend", "Lega A", "Lega B", write_it=True) == 0
        assert files.list("") == listed
    assert "already split" in capsys.readouterr().out


def test_the_league_more_answers_used_keeps_the_players_key() -> None:
    with aws() as client:
        files = _home(client, told_second=6)
        assert restore_league.run(client, BUCKET, "friend", "Lega A", "Lega B", write_it=True) == 0
        rules = RulesStore(Path("league"), files)
        stays, moved = rules.get("friend"), rules.get("friend--2")
        assert stays is not None
        assert moved is not None
        assert (stays.rules, moved.rules) == (SECOND, FIRST)
        assert which(LeagueStore(Path("league"), files), "friend", "Lega A") == Chosen(
            "friend--2", "Lega A", several=True
        )


def test_a_home_it_cant_split_is_left_alone(capsys: pytest.CaptureFixture[str]) -> None:
    with aws() as client:
        files = _home(client)
        files.write("friend-fielded.json", "{}\n")
        assert restore_league.run(client, BUCKET, "friend", "Lega A", "Lega B", write_it=True) == 1
        assert files.read("friend-leagues.json") is None
    assert "fielded lineups" in capsys.readouterr().out
