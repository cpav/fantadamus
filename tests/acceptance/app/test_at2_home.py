"""mvp-app AT-2 (R2; design C2): every store is found from one home. Nothing works out a folder from
another's, and the commands given one home read the files each other wrote."""

from __future__ import annotations

import argparse
import re
from pathlib import Path

import pytest
from mcp import Client

from fantadamus.advice.advisor import load_reading_list
from fantadamus.cli import __main__ as cli
from fantadamus.core.clock import fixed_clock
from fantadamus.lake.home import DEFAULT_HOME, Stores
from fantadamus.mcp.server import build_advisor, load_instructions
from fantadamus.web.collector import CollectReport, load_collector
from tests.xy_harness import CLUBS, NOW, ROOT, classic_with

SRC = ROOT / "src" / "fantadamus"
pytestmark = pytest.mark.anyio


def test_at2_no_folder_is_worked_out_from_another() -> None:
    for path in sorted(SRC.rglob("*.py")):
        text, name = path.read_text(encoding="utf-8"), path.relative_to(SRC).as_posix()
        assert "root.parent" not in text, name
        if name != "lake/home.py":
            assert "data/local" not in text, name


def test_at2_every_command_takes_a_home() -> None:
    parser = cli._parser()
    commands = next(action for action in parser._actions if isinstance(action, argparse._SubParsersAction))
    for name, command in commands.choices.items():
        options = {option for action in command._actions for option in action.option_strings}
        assert "--lake" not in options, name
        assert "--home" in options, name
    assert re.search(str(DEFAULT_HOME), cli.HOME_HELP)


def _args(command: str, home: Path, *more: str) -> argparse.Namespace:
    return cli._parser().parse_args([command, "--home", str(home), *more])


async def test_at2_the_commands_find_each_others_files(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    home = tmp_path / "elsewhere"
    server = build_advisor(
        Stores.at(home),
        allowed_hosts=["example.org"],
        clubs=CLUBS,
        reading=load_reading_list(ROOT / "config" / "reading_list.toml"),
        user="owner",
        clock=fixed_clock(NOW),
        instructions=load_instructions(ROOT / "docs" / "agent-prompt.md"),
        collector=load_collector(ROOT / "config" / "reading_list.toml"),
    )
    async with Client(server) as client:
        assert not (await client.call_tool("set_league_rules", {"rules": classic_with()})).is_error
    assert cli._stores(_args("collect", home)).rules.get("owner") is not None  # what `serve` stored

    Stores.at(home).collect_log.append(CollectReport(started_at=NOW, finished_at=NOW, round=12, pages=[]))
    assert cli.main(["collect", "--report", "--home", str(home)]) == 0
    assert "Last run: " in capsys.readouterr().out  # what a collection logged, as `collect --report` reads it
    assert cli.main(["alerts", "--home", str(home)]) == 0
    assert "No alert yet" in capsys.readouterr().out
    assert cli.main(["calibrate", "--round", "12", "--home", str(home)]) == 1  # an empty lake: nothing scored
    assert sorted(path.name for path in home.iterdir()) == ["collect", "league"]
    assert not (tmp_path / "data").exists()
