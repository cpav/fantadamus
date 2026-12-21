"""AT-1: two leagues with different rules and squads are saved, asked about in turn, renamed, set aside and
brought back; neither changes the other, and a second player's league of the same name stays apart; a sixth
is refused (mvp-leagues R1, R2.4, R3.4)."""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

import pytest
from mcp import Client

from fantadamus.core.clock import fixed_clock
from fantadamus.lake.duckdb_store import LakeStore
from fantadamus.league.rules import RulesStore
from fantadamus.league.squads import SquadStore
from tests.leagues_data import LINEUP_INPUT
from tests.roles_data import stats_row
from tests.xy_harness import NOW, classic_with, harness_app, harness_server, harness_stores, send

pytestmark = pytest.mark.anyio

READ = NOW - dt.timedelta(hours=1)
CLUBS = ("Alfa", "Beta", "Gamma", "Delta")
NAMES = [f"Giocatore {n}" for n in range(1, 15)]
FIRST = classic_with(lineup=LINEUP_INPUT)
SECOND = classic_with(goal=4.0, lineup=LINEUP_INPUT | {"bench_size": 12})


async def _call(client: Any, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
    result = await client.call_tool(tool, arguments)
    assert not result.is_error, result
    content: dict[str, Any] | None = result.structured_content
    assert content is not None
    return content


async def test_at1_two_leagues_kept_apart(tmp_path: Path) -> None:
    store = LakeStore(tmp_path)
    app = harness_app(harness_stores(store), fixed_clock(NOW))
    rules, squads = RulesStore(tmp_path / "league"), SquadStore(tmp_path / "league")
    async with Client(harness_server(app, "user-1")) as client:
        assert (await _call(client, "set_league_rules", {"rules": FIRST}))["status"] == "stored"
        for n, name in enumerate(NAMES):
            row = stats_row(CLUBS[n % 4], "C", "C", 9100 + n, name=name)
            assert not (await send(client, "submit_player_season", row, READ)).is_error
        assert (await _call(client, "set_squad", {"players": NAMES[:8]}))["status"] == "stored"

        asked = await _call(client, "set_league_rules", {"rules": SECOND, "league": "Lega Due"})
        assert asked["status"] == "name_first"
        assert rules.get("user-1--2") is None

        named = await _call(client, "leagues", {"to": "Lega Uno"})
        assert named["status"] == "leagues"
        assert [league["name"] for league in named["leagues"]] == ["Lega Uno"]
        saved = await _call(client, "set_league_rules", {"rules": SECOND, "league": "Lega Due"})
        assert saved["status"] == "stored"
        assert saved["league"] == "Lega Due"
        squad = await _call(client, "set_squad", {"players": NAMES[6:14], "league": "lega due"})
        assert squad["status"] == "stored"
        assert squad["league"] == "Lega Due"

        first, second = rules.get("user-1"), rules.get("user-1--2")
        assert first is not None
        assert second is not None
        assert first.rules.lineup is not None
        assert second.rules.lineup is not None
        assert (first.rules.lineup.bench_size, second.rules.lineup.bench_size) == (7, 12)
        mine, other = squads.get("user-1"), squads.get("user-1--2")
        assert mine is not None
        assert other is not None
        assert {player.name for player in mine.players} == set(NAMES[:8])
        assert {player.name for player in other.players} == set(NAMES[6:14])

        unnamed = await _call(client, "set_league_rules", {"rules": FIRST})
        assert unnamed["status"] == "league"
        assert unnamed["leagues"] == ["Lega Uno", "Lega Due"]

        renamed = await _call(client, "leagues", {"name": "Lega Due", "to": "Serie B"})
        assert [league["name"] for league in renamed["leagues"]] == ["Lega Uno", "Serie B"]
        aside = await _call(client, "leagues", {"set_aside": "Serie B"})
        assert [league["active"] for league in aside["leagues"]] == [True, False]
        refused = await _call(client, "set_squad", {"players": NAMES[:8], "league": "Serie B"})
        assert refused["status"] == "league"
        back = await _call(client, "leagues", {"bring_back": "serie b"})
        assert [league["active"] for league in back["leagues"]] == [True, True]
        assert squads.get("user-1--2") == other

        for n in range(3, 6):
            assert (await _call(client, "set_league_rules", {"rules": FIRST, "league": f"Lega {n}"}))[
                "status"
            ] == "stored"
        sixth = await _call(client, "set_league_rules", {"rules": FIRST, "league": "Lega 6"})
        assert sixth["status"] == "refused"
        assert "5 leagues are active" in sixth["message"]

    async with Client(harness_server(app, "user-2")) as client:
        theirs = await _call(client, "set_league_rules", {"rules": SECOND, "league": "Lega Uno"})
        assert theirs["status"] == "stored"
        assert rules.get("user-2") is not None
    still = rules.get("user-1")
    assert still is not None
    assert still.rules == first.rules
