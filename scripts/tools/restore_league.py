"""Split a player's two leagues, the second of which replaced the first before leagues existed (mvp-leagues
design C8; R5.3, R5.4). A one-off, run once as the deploy profile, after the slice is deployed.

The first league's rules are the copy kept when the second's replaced them, and its squad the bucket's version
of the squads file from before; the second league is what's stored now. The league the logged answers used
keeps the player's key, so that what each was told stays with the league it was told for; the other gets
`<player>--2`. Nothing is deleted, and the bucket keeps every version. Without `--write` it prints what it
would do, by counts only.

Usage: python -m scripts.tools.restore_league <player> --first <name> --second <name> [--write]
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from fantadamus.lake.alert_log import AlertLine
from fantadamus.lake.decision_log import Decision
from fantadamus.lake.files import Files, update
from fantadamus.league.leagues import SEPARATOR, LeagueStore
from fantadamus.league.rules import RulesStore, StoredRules
from fantadamus.league.squads import MINE, SquadStore, StoredSquad
from scripts.tools import private_config

PREFIX = "home"


@dataclass(frozen=True)
class Found:
    """One of the two leagues, as the home keeps it."""

    rules: StoredRules
    rules_text: str
    squads_text: str
    own: int
    """Players in the player's own squad."""
    told: int
    """Logged answers that used its rules."""
    alerts: int
    """Alert-log lines while its rules were the ones stored."""


@dataclass(frozen=True)
class Split:
    first: Found
    second: Found
    stays: Literal["first", "second"]
    """The league that keeps the player's key: the one more logged answers used, the first on a tie."""


def _own_squad(squads_text: str) -> StoredSquad | None:
    own = json.loads(squads_text).get("teams", {}).get(MINE)
    return None if own is None else StoredSquad.model_validate(own)


def _own(squads_text: str) -> int:
    own = _own_squad(squads_text)
    return len(own.players) if own is not None else 0


def _own_saved(squads_text: str) -> dt.datetime | None:
    own = _own_squad(squads_text)
    return own.saved_at if own is not None else None


def find(
    files: Files,
    player: str,
    older_squads: Sequence[str],
    decisions: Sequence[Decision],
    alerts: Sequence[AlertLine],
) -> Split | str:
    """The two leagues, or why they can't be split here. `older_squads` are the squads file's earlier
    versions, newest first."""
    if files.read(f"{player}-leagues.json") is not None:
        return "the player's leagues are already split: nothing to do"
    if any(name.startswith(f"{player}{SEPARATOR}") for name in files.list("")):
        return f"a league is already stored under {player}{SEPARATOR}…: look before splitting"
    if files.read(f"{player}-fielded.json") is not None:
        return "the player has fielded lineups, which this script can't split"
    second_text, squads_text = files.read(f"{player}.json"), files.read(f"{player}-squads.json")
    if second_text is None or squads_text is None:
        return "the player has no rules or no squad stored"
    second = StoredRules.model_validate_json(second_text)
    kept = [
        (StoredRules.model_validate_json(text), text)
        for name in files.list("")
        if name.startswith(f"{player}.") and name != f"{player}.json"
        if (text := files.read(name)) is not None
    ]
    earlier = [(rules, text) for rules, text in kept if rules.saved_at < second.saved_at]
    if not earlier:
        return "no copy of earlier rules is kept: there's no first league to restore"
    first_rules, first_text = max(earlier, key=lambda found: found[0].saved_at)
    first_squads = next(
        (
            text
            for text in older_squads
            if (saved := _own_saved(text)) is not None and saved < second.saved_at and text != squads_text
        ),
        None,
    )
    if first_squads is None:
        return "no earlier version of the squad is kept: the first league's squad can't be restored"
    mine = [decision for decision in decisions if decision.user == player]
    told = {
        which: sum(decision.rules.saved_at == rules.saved_at for decision in mine)
        for which, rules in (("first", first_rules), ("second", second))
    }
    lines = [line for line in alerts if line.user == player]
    first = Found(
        first_rules,
        first_text,
        first_squads,
        _own(first_squads),
        told["first"],
        sum(line.logged_at < second.saved_at for line in lines),
    )
    now = Found(
        second,
        second_text,
        squads_text,
        _own(squads_text),
        told["second"],
        sum(line.logged_at >= second.saved_at for line in lines),
    )
    return Split(first, now, "second" if told["second"] > told["first"] else "first")


def plan(split: Split, player: str, first: str, second: str) -> list[str]:
    """What `write` would do, by counts and times only."""
    moved = f"{player}{SEPARATOR}2"
    keys = (
        {"first": player, "second": moved} if split.stays == "first" else {"first": moved, "second": player}
    )
    lines = []
    for which, found, name in (("first", split.first, first), ("second", split.second, second)):
        lines.append(
            f"{which} league, named {name!r}: rules saved {found.rules.saved_at:%Y-%m-%d %H:%M} UTC, own "
            f"squad of {found.own}, {found.told} logged answers and {found.alerts} alert lines with it -> "
            f"{keys[which]}"
        )
    lines.append(
        f"{player} keeps the {split.stays} league, the one its logged answers used; nothing is deleted"
    )
    return lines


def write(files: Files, split: Split, player: str, first: str, second: str) -> None:
    """The split: the league that moves is written under its new key first, then the index, then the player's
    own files, if the first league is the one that stays. Each write is conditional."""
    moved = f"{player}{SEPARATOR}2"
    moving = split.second if split.stays == "first" else split.first
    RulesStore(Path("league"), files).set(moved, moving.rules.rules, at=moving.rules.saved_at)
    update(files, f"{moved}-squads.json", lambda held: _new(held, moving.squads_text))
    leagues = LeagueStore(Path("league"), files)
    leagues.name(player, player, first if split.stays == "first" else second)
    leagues.add(player, second if split.stays == "first" else first)
    if split.stays == "first":
        _restore(files, f"{player}.json", split.first.rules_text, split.second.rules)
        replaced = split.second.squads_text
        saved = _own_saved(replaced)
        if saved is not None:  # kept, as R2.3 keeps a replaced squad
            files.write(f"{player}-squads.{saved:%Y%m%dT%H%M%S%fZ}.json", replaced)
        update(files, f"{player}-squads.json", lambda held: _same(held, replaced, split.first.squads_text))


def _new(held: str | None, text: str) -> str:
    if held is not None:
        raise RuntimeError("a squad is already stored under the new key")
    return text


def _same(held: str | None, expected: str, text: str) -> str:
    if held != expected:
        raise RuntimeError("the stored file changed while splitting: run again to look")
    return text


def _restore(files: Files, path: str, text: str, replaced: StoredRules) -> None:
    def change(held: str | None) -> str:
        if held is None or StoredRules.model_validate_json(held).saved_at != replaced.saved_at:
            raise RuntimeError("the stored rules changed while splitting: run again to look")
        files.write(f"{replaced.user}.{replaced.saved_at:%Y%m%dT%H%M%S%fZ}.json", held)
        return text

    update(files, path, change)


def older_versions(client: Any, bucket: str, key: str) -> list[str]:
    """The texts of a file's earlier versions in a versioned bucket, newest first."""
    listed = client.list_object_versions(Bucket=bucket, Prefix=key).get("Versions", [])
    earlier = sorted(
        (version for version in listed if version["Key"] == key and not version["IsLatest"]),
        key=lambda version: version["LastModified"],
        reverse=True,
    )
    return [
        client.get_object(Bucket=bucket, Key=key, VersionId=version["VersionId"])["Body"]
        .read()
        .decode("utf-8")
        for version in earlier
    ]


def run(client: Any, bucket: str, player: str, first: str, second: str, *, write_it: bool) -> int:
    from fantadamus.lake.alert_log import AlertLog
    from fantadamus.lake.decision_log import DecisionLog
    from fantadamus.lake.s3_files import S3Files

    def at(folder: str) -> S3Files:
        return S3Files(client, bucket, f"{PREFIX}/{folder}")

    files = at("league")
    found = find(
        files,
        player,
        older_versions(client, bucket, f"{PREFIX}/league/{player}-squads.json"),
        DecisionLog(Path("online/decisions"), at("decisions")).read(),
        AlertLog(Path("online/alerts"), at("alerts")).read(),
    )
    if isinstance(found, str):
        print(f"Not split: {found}.")
        return 0 if found.startswith("the player's leagues are already split") else 1
    for line in plan(found, player, first, second):
        print(line)
    if not write_it:
        print("Nothing written: pass --write to split.")
        return 0
    write(files, found, player, first, second)
    squads, rules = SquadStore(Path("league"), files), RulesStore(Path("league"), files)
    for league in LeagueStore(Path("league"), files).leagues(player):
        held, own = rules.get(league.key), squads.get(league.key, MINE)
        print(
            f"Written: {league.key}: rules saved {held.saved_at:%Y-%m-%d %H:%M} UTC, own squad of "
            f"{len(own.players)}"
            if held is not None and own is not None
            else f"Written: {league.key}: missing its rules or squad"
        )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m scripts.tools.restore_league")
    parser.add_argument("player", help="the player's pseudonymous user")
    parser.add_argument("--first", required=True, help="the first league's name")
    parser.add_argument("--second", required=True, help="the second league's name")
    parser.add_argument("--write", action="store_true", help="split; without it, only print what it would do")
    args = parser.parse_args(argv)
    try:
        config = private_config.load()
        profile = private_config.value(config, "aws", "deploy_profile")
        region = private_config.value(config, "aws", "region")
        bucket = private_config.value(config, "online", "bucket")
    except private_config.MissingConfigError as error:
        print(error, file=sys.stderr)
        return 1
    import boto3  # here, not at the top: only this owner's step needs AWS

    client = boto3.Session(profile_name=profile, region_name=region).client("s3")
    return run(client, bucket, args.player, args.first, args.second, write_it=args.write)


if __name__ == "__main__":
    sys.exit(main())
