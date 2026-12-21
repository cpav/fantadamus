"""AT-6: a player with one league sees every answer as before: no league in it, and naming the league changes
nothing; what was logged before it had a name is still its own (mvp-leagues R5.1, R5.2). The owner's home is
compared answer by answer with `scripts/tools/answers.py` in the slice's report."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from tests.lineup_harness import a_round

pytestmark = pytest.mark.anyio

QUESTIONS: tuple[tuple[str, dict[str, Any]], ...] = (
    ("best_lineup", {}),
    ("compare_players", {"first": "Alfa Nove", "second": "Gamma Nove"}),
    ("player_outlook", {"player": "Alfa Nove"}),
    ("match_card", {"club": "Alfa"}),
    ("round_overview", {}),
)


async def _answers(client: Any, **options: Any) -> dict[str, dict[str, Any]]:
    found: dict[str, dict[str, Any]] = {}
    for tool, arguments in QUESTIONS:
        result = await client.call_tool(tool, arguments | (options if tool != "round_overview" else {}))
        assert not result.is_error, result
        assert result.structured_content is not None
        found[tool] = result.structured_content
    return found


async def test_at6_one_league_answers_unchanged(tmp_path: Path) -> None:
    async with a_round(tmp_path) as here:
        before = await _answers(here.client)
        for tool, answer in before.items():
            assert not {"league", "leagues"} & set(answer), tool
        named = await here.client.call_tool("leagues", {"to": "Lega Uno"})
        assert not named.is_error
        assert await _answers(here.client) == before
        assert await _answers(here.client, league="lega uno") == before
        assert {line.user for line in here.log.read()} == {"user-1"}
