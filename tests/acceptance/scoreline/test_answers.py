"""mvp-scoreline AT-8 (R4.1 to R4.4): a comparison and an outlook show each player's scoreline term with his
club's usual goals; what would flip a comparison moves his match's expected goals, once his role has a value;
a card shows each side's defence; the lineup's answer and the agent prompt keep their shape."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any

import pytest
from mcp import Client

from fantadamus.engine import constants, outfield
from fantadamus.lake.duckdb_store import LakeStore
from fantadamus.mcp.tools.lineup import LineupResult
from tests.roles_data import ROLE_PLAYERS
from tests.unit.test_repo_hygiene import _agent_prompt
from tests.xy_harness import NOW, ask, collect, send, set_classic, tools

pytestmark = [pytest.mark.anyio, pytest.mark.usefixtures("start_values")]

READ = NOW - dt.timedelta(hours=1)
DEFENDERS = ("Alfa Due", "Gamma Due")
"""A defender of each match: Alfa at home to Beta, Gamma at home to Delta."""


async def _filled(client: Client) -> None:
    await set_classic(client)
    await collect(client, READ)
    for player in ROLE_PLAYERS:
        assert not (await send(client, "submit_player_season", player, READ)).is_error


async def _compared(tmp_path: Path) -> dict[str, Any]:
    async with tools(LakeStore(tmp_path)) as client:
        await _filled(client)
        result = await ask(client, *DEFENDERS)
    assert result["status"] == "answer", result
    answer: dict[str, Any] = result["answer"]
    return answer


def _set(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(outfield, "FIXTURE_EFFECT", 0.0)
    monkeypatch.setattr(constants, "CONCEDED_VOTE_D", 0.35)
    monkeypatch.setattr(constants, "SCORED_VOTE_D", 0.10)


async def test_at8_the_fixture_line(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """With the values at 0 each defender's term is 0 and his club's usual goals are the table's; once they're
    set, his expected vote moves by exactly his term, less the fixture term it takes the place of."""
    today = await _compared(tmp_path / "today")
    _set(monkeypatch)
    later = await _compared(tmp_path / "later")
    for before, after in zip(today["players"], later["players"], strict=True):
        assert before["value"]["scoreline"] == 0.0
        assert before["club_scored_per_match"] > 0
        assert before["club_conceded_per_match"] > 0
        assert after["value"]["scoreline"] != 0.0
        fixture = 0.3 * (before["p_win"] - before["p_loss"])
        moved = after["value"]["expected_vote"] - before["value"]["expected_vote"]
        assert moved == pytest.approx(after["value"]["scoreline"] - fixture)


async def test_at8_the_flip_moves_the_match(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Once defenders have a value per goal conceded, the comparison says how many goals the leader's opponent
    would need to be expected to score for the order to change."""
    _set(monkeypatch)
    answer = await _compared(tmp_path)
    leader = next(part for part in answer["players"] if part["name"] == answer["flip"]["player"])
    above = answer["flip"]["opponent_xg_above"]
    assert above is not None
    assert above > leader["opponent_xg"]


async def test_at8_no_flip_with_the_values_at_0(tmp_path: Path) -> None:
    """With the values at 0 an outfield comparison's flip is today's: no opponent's xG is searched."""
    answer = await _compared(tmp_path)
    assert answer["flip"]["opponent_xg_above"] is None


async def test_at8_the_card_shows_each_defence(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A card gives each side's defence its term, from the match's expected goals and the side's season; 0
    with the values at 0. The card stays within 15 KB."""
    for values in (False, True):
        if values:
            _set(monkeypatch)
        async with tools(LakeStore(tmp_path / str(values))) as client:
            await _filled(client)
            result = await client.call_tool("match_card", {"club": "Alfa"})
        assert not result.is_error, result
        card = result.structured_content
        assert card is not None
        numbers = card["card"]["numbers"]
        for side, other in (("home", "away"), ("away", "home")):
            mine, theirs = numbers[side], numbers[other]
            season = mine["season"]
            expected = -0.35 * (theirs["expected_goals"] - season["goals_against_per_match"]) + 0.10 * (
                mine["expected_goals"] - season["goals_for_per_match"]
            )
            # the card rounds its numbers to three decimals
            assert mine["defence_scoreline"] == (pytest.approx(expected, abs=2e-3) if values else 0.0)
        assert len(json.dumps(card).encode()) < 15_000


def test_at8_the_prompt_unchanged() -> None:
    """The agent prompt doesn't grow: the tools' descriptions say how to show the term."""
    prompt = _agent_prompt()
    assert len(prompt) <= 12_911
    assert "scoreline" not in prompt


def test_at8_the_lineup_keeps_its_shape() -> None:
    """The lineup's answer gains nothing: no player in it carries the term."""
    assert "scoreline" not in json.dumps(LineupResult.model_json_schema())
    assert "club_conceded_per_match" not in json.dumps(LineupResult.model_json_schema())
