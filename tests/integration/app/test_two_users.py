"""mvp-app P2 and AT-4 (R3.3; design C4): one application in one process serves two users, each from their own
rules and squads."""

from __future__ import annotations

from pathlib import Path

import pytest
from mcp import Client

from fantadamus.advice.advisor import load_reading_list
from fantadamus.advice.app import Config, build_app
from fantadamus.core.clock import fixed_clock
from fantadamus.lake.home import Stores
from fantadamus.league.rules import CLASSIC
from fantadamus.mcp.server import AdvisorServer
from fantadamus.mcp.tools import register_tools
from fantadamus.web.collector import load_collector
from tests.lineup_harness import LEAGUE
from tests.xy_harness import CLUBS, NOW, ROOT

pytestmark = pytest.mark.anyio


def _config() -> Config:
    reading = ROOT / "config" / "reading_list.toml"
    return Config(("example.org",), CLUBS, load_reading_list(reading), load_collector(reading))


async def test_at4_one_application_two_users(tmp_path: Path) -> None:
    app = build_app(Stores.at(tmp_path), _config(), fixed_clock(NOW), transport=None)
    first, second = AdvisorServer(name="first"), AdvisorServer(name="second")
    register_tools(first, app, lambda _context: "user-a")
    register_tools(second, app, lambda _context: "user-b")
    async with Client(first) as a, Client(second) as b:
        rules = CLASSIC.model_dump() | {"lineup": LEAGUE}  # a league ready for a lineup
        assert not (await a.call_tool("set_league_rules", {"rules": rules})).is_error
        for_b = (await b.call_tool("best_lineup", {})).structured_content
        for_a = (await a.call_tool("best_lineup", {})).structured_content
    assert for_b is not None
    assert for_a is not None
    assert for_b["status"] == "setup"  # b has no rules: a's aren't b's
    assert for_a["status"] == "squad"  # a's rules are kept, and a has no squad
    assert app.stores.rules.get("user-a") is not None
    assert app.stores.rules.get("user-b") is None
    assert app.advisor("user-a").user == "user-a"
