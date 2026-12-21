"""AT-3: with two leagues, each league-dependent tool asks which and gives no number; with the league named,
it answers under that league's rules and says so; an unknown name is refused; the overview never asks
(mvp-leagues R3.1 to R3.7)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from tests.lineup_harness import LEAGUE, a_round
from tests.xy_harness import classic_with

pytestmark = pytest.mark.anyio

ASKED: tuple[tuple[str, dict[str, Any], str], ...] = (
    ("best_lineup", {}, "lineup"),
    ("compare_players", {"first": "Alfa Nove", "second": "Gamma Nove"}, "answer"),
    ("player_outlook", {"player": "Alfa Nove"}, "answer"),
    ("match_card", {"club": "Alfa"}, "card"),
    ("review_round", {"round": 10}, "review"),
)


async def _call(client: Any, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
    result = await client.call_tool(tool, arguments)
    assert not result.is_error, result
    content: dict[str, Any] | None = result.structured_content
    assert content is not None
    return content


async def test_at3_each_answer_for_one_league(tmp_path: Path) -> None:
    async with a_round(tmp_path) as here:
        client = here.client
        assert (await _call(client, "leagues", {"to": "Lega Uno"}))["status"] == "leagues"
        richer = classic_with(goal=4.5, lineup=LEAGUE)
        saved = await _call(client, "set_league_rules", {"rules": richer, "league": "Lega Due"})
        assert saved["status"] == "stored"
        squad = await _call(client, "set_squad", {"players": list(here.squad_names), "league": "Lega Due"})
        assert squad["status"] == "stored"

        for tool, arguments, number in ASKED:
            asked = await _call(client, tool, arguments)
            assert asked["status"] == "league", tool
            assert asked["leagues"] == ["Lega Uno", "Lega Due"]
            assert asked.get(number) is None, tool

        one = await _call(client, "player_outlook", {"player": "Alfa Nove", "league": "Lega Uno"})
        two = await _call(client, "player_outlook", {"player": "Alfa Nove", "league": "lega due"})
        assert (one["status"], two["status"]) == ("outlook", "outlook")
        assert (one["league"], two["league"]) == ("Lega Uno", "Lega Due")
        worth = [answer["answer"]["players"][0]["value"]["e_start"] for answer in (one, two)]
        assert worth[1] > worth[0]  # a goal is worth more in the second league

        lineup = await _call(client, "best_lineup", {"league": "Lega Due"})
        assert lineup["status"] == "lineup"
        assert lineup["league"] == "Lega Due"
        card = await _call(client, "match_card", {"club": "Alfa", "league": "Lega Uno"})
        assert card["status"] == "card"
        assert card["league"] == "Lega Uno"

        unknown = await _call(client, "player_outlook", {"player": "Alfa Nove", "league": "Lega Tre"})
        assert unknown["status"] == "league"
        assert "no league called Lega Tre" in unknown["message"]
        overview = await _call(client, "round_overview", {})
        assert overview["status"] == "overview"
        assert "league" not in overview
