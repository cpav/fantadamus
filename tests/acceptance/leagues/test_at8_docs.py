"""AT-8: the tools' descriptions and inputs carry the league step, so the prompt players have already
pasted needs no change; the prompt stays inside its budget; the guide and the profile cover several leagues
(mvp-leagues R6.1, R6.2). That the slice adds no dependency or AWS resource (R7.2) is the unchanged `uv.lock`
and plan snapshot, which `make check` already compares."""

from __future__ import annotations

from pathlib import Path

import pytest

from fantadamus.core.clock import fixed_clock
from fantadamus.lake.duckdb_store import LakeStore
from tests.unit.test_repo_hygiene import PROMPT_BUDGET, _agent_prompt
from tests.xy_harness import NOW, harness_app, harness_server, harness_stores

pytestmark = pytest.mark.anyio

ROOT = Path(__file__).resolve().parents[3]
ASKING = ("best_lineup", "compare_players", "player_outlook", "match_card", "review_round")
SAVING = ("set_league_rules", "set_squad")


async def test_at8_the_tools_carry_the_league_step(tmp_path: Path) -> None:
    app = harness_app(harness_stores(LakeStore(tmp_path)), fixed_clock(NOW))
    tools = {tool.name: tool for tool in await harness_server(app).list_tools()}
    assert "leagues" in tools
    for name in (*ASKING, *SAVING):
        assert "league" in tools[name].input_schema["properties"], name
    for name in ASKING:
        assert "With several leagues, pass league" in (tools[name].description or ""), name
    for name in SAVING:
        assert "same_league" in tools[name].input_schema["properties"], name
        assert "user's leagues" in (tools[name].description or "") or "several leagues" in (
            tools[name].description or ""
        ), name


def test_at8_the_prompt_needs_no_change_and_the_guides_cover_several_leagues() -> None:
    assert len(_agent_prompt()) < PROMPT_BUDGET  # measured as the hygiene test measures it
    guide = (ROOT / "docs" / "player-setup.md").read_text(encoding="utf-8")
    assert "## Several leagues" in guide
    for step in (
        "Add a league",
        "Ask about one",
        "Nothing is replaced by mistake",
        "Rename, leave or come back",
    ):
        assert step in guide, step
    profile = (ROOT / "docs" / "league-profile-template.md").read_text(encoding="utf-8")
    assert "Fill in one profile for each" in profile
