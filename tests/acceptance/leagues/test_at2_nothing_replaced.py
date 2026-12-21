"""AT-2: the friend's case replayed on synthetic data. New rules, then a squad sharing 2 of its 8 players with
the stored one, saved with no league named: nothing is stored and the league is asked for. A squad with three
transfers is stored, and the one it replaces is kept (mvp-leagues R2)."""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

import pytest

from fantadamus.lake.duckdb_store import LakeStore
from fantadamus.league.rules import RulesStore
from fantadamus.league.squads import SquadStore
from tests.leagues_data import LINEUP_INPUT
from tests.roles_data import stats_row
from tests.xy_harness import NOW, classic_with, send, tools

pytestmark = pytest.mark.anyio

READ = NOW - dt.timedelta(hours=1)
CLUBS = ("Alfa", "Beta", "Gamma", "Delta")
NAMES = [f"Giocatore {n}" for n in range(1, 15)]


async def _call(client: Any, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
    result = await client.call_tool(tool, arguments)
    assert not result.is_error, result
    content: dict[str, Any] | None = result.structured_content
    assert content is not None
    return content


async def _known(client: Any) -> None:
    for n, name in enumerate(NAMES):
        row = stats_row(CLUBS[n % 4], "C", "C", 9100 + n, name=name)
        assert not (await send(client, "submit_player_season", row, READ)).is_error


async def test_at2_nothing_replaced_by_accident(tmp_path: Path) -> None:
    store = LakeStore(tmp_path)
    rules, squads = RulesStore(tmp_path / "league"), SquadStore(tmp_path / "league")
    first_rules = classic_with(lineup=LINEUP_INPUT)
    other_rules = classic_with(goal=4.0, lineup=LINEUP_INPUT | {"bench_size": 12})
    async with tools(store) as client:
        assert (await _call(client, "set_league_rules", {"rules": first_rules}))["status"] == "stored"
        await _known(client)
        first = await _call(client, "set_squad", {"players": NAMES[:8]})
        assert first["status"] == "stored"

        asked = await _call(client, "set_league_rules", {"rules": other_rules})
        assert asked["status"] == "which_league"
        assert asked["differs"] == ["events", "lineup.bench_size"]
        held = rules.get("user-1")
        assert held is not None
        assert held.rules.lineup is not None
        assert held.rules.lineup.bench_size == 7

        other = NAMES[6:14]  # 2 of its 8 players are in the stored squad
        asked = await _call(client, "set_squad", {"players": other})
        assert asked["status"] == "which_league"
        assert "2 of its 8 players" in asked["message"]
        stored = squads.get("user-1")
        assert stored is not None
        assert {player.name for player in stored.players} == set(NAMES[:8])

        transfers = [*NAMES[:5], *NAMES[8:11]]  # three players changed
        assert (await _call(client, "set_squad", {"players": transfers}))["status"] == "stored"
        assert any(name.startswith("user-1-squads.") for name in squads.files.list(""))

        confirmed = await _call(client, "set_squad", {"players": other, "same_league": True})
        assert confirmed["status"] == "stored"
