"""mvp-gate AT-8 (R5.1, R5.3): a round copied from the one the worker built is the round built in place
(design C6). Silver files take new names each time they are written, so a round is compared by what it holds
and what it answers: the bronze, the logs and the robots cache file by file, and a lineup, a card and an
outlook."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import pytest

from fantadamus.lake.duckdb_store import LakeStore
from tests import tool_cache
from tests.lineup_harness import Round, a_round, built_rounds
from tests.xy_harness import NOW, tools

pytestmark = pytest.mark.anyio


def _files(root: Path) -> dict[str, str]:
    """Every file but the silver ones, by path and content."""
    return {
        str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.rglob("*"))
        if path.is_file() and "silver" not in path.relative_to(root).parts
    }


async def _answers(here: Round) -> list[Any]:
    at = {"as_of": NOW.isoformat()}
    card = await here.client.call_tool("match_card", {"club": "Alfa", **at})
    outlook = await here.client.call_tool("player_outlook", {"player": "Alfa Nove", **at})
    return [await here.ask(**at), card.structured_content, outlook.structured_content]


async def test_at8_a_copied_round_is_the_built_round(tmp_path: Path) -> None:
    async with a_round(tmp_path / "built", shared=False) as built:
        expected = await _answers(built)
    async with a_round(tmp_path / "copied") as copied:
        assert await _answers(copied) == expected
    assert _files(tmp_path / "copied") == _files(tmp_path / "built")


async def test_at8_an_asked_round_copied_is_the_asked_round(tmp_path: Path) -> None:
    async with a_round(tmp_path / "built", shared=False) as built:
        await built.ask()
        before = _files(tmp_path / "built")
        expected = await _answers(built)
    async with a_round(tmp_path / "copied", asked=True) as copied:
        assert _files(tmp_path / "copied") == before
        assert await _answers(copied) == expected


async def test_at8_the_fake_web_keeps_the_set_ups_requests(tmp_path: Path) -> None:
    for asked in (False, True):
        async with a_round(tmp_path / f"built-{asked}", shared=False) as built:
            if asked:
                await built.ask()
            expected = [call[0] for call in built.web.calls]
        async with a_round(tmp_path / f"copied-{asked}", asked=asked) as copied:
            assert [call[0] for call in copied.web.calls] == expected
            assert expected


async def test_at8_a_test_changes_only_its_own_copy(tmp_path: Path) -> None:
    async with a_round(tmp_path / "first") as first:
        (first.store.root / "mine.txt").write_text("only here")
        await first.ask()
    shared = {path: _files(path) for path in built_rounds()}
    async with a_round(tmp_path / "second") as second:
        assert not (second.store.root / "mine.txt").exists()
    assert {path: _files(path) for path in built_rounds()} == shared


async def test_at8_a_cached_schema_is_a_fresh_one(tmp_path: Path) -> None:
    """mvp-gate R5.2: a tool made once per worker lists exactly as one made afresh, as outside the tests."""
    async with tools(LakeStore(tmp_path / "cached")) as client:
        cached = (await client.list_tools()).tools
    assert tool_cache.cached() >= len(cached) > 0
    with tool_cache.disabled():
        async with tools(LakeStore(tmp_path / "fresh")) as client:
            fresh = (await client.list_tools()).tools
    assert [tool.model_dump() for tool in cached] == [tool.model_dump() for tool in fresh]
