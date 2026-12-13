"""mvp-app AT-5 (R4; design C4): every harness wires the tools as `serve` does, and the tools are the ones
the README and the agent prompt name."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from fantadamus.advice.advisor import load_reading_list
from fantadamus.advice.app import Config, build_app
from fantadamus.core.clock import fixed_clock
from fantadamus.lake.home import Stores
from fantadamus.mcp.server import AdvisorServer
from fantadamus.mcp.tools import register_tools
from fantadamus.web.collector import load_collector
from tests.xy_harness import CLUBS, NOW

ROOT = Path(__file__).resolve().parents[3]
pytestmark = pytest.mark.anyio


def test_at5_no_harness_registers_a_tool() -> None:
    found = [
        path.relative_to(ROOT).as_posix()
        for path in sorted((ROOT / "tests").rglob("*.py"))
        if re.search(r"\b[a-z_]+\.register\(server", path.read_text(encoding="utf-8"))
    ]
    assert found == []


async def test_at5_the_tools_are_the_documented_ones(tmp_path: Path) -> None:
    reading = ROOT / "config" / "reading_list.toml"
    config = Config(("example.org",), CLUBS, load_reading_list(reading), load_collector(reading))
    server = AdvisorServer(name="fantadamus")
    register_tools(server, build_app(Stores.at(tmp_path), config, fixed_clock(NOW)), lambda _context: "owner")
    served = {tool.name for tool in await server.list_tools()}
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    sentence = readme.split("`uv run fantadamus serve` starts the MCP server on stdio:", 1)[1].split(
        "tools.", 1
    )[0]
    named = set(re.findall(r"`([a-z_]+)`", sentence))
    assert served - {name for name in served if name.startswith("submit_")} == named
    prompt = (ROOT / "docs" / "agent-prompt.md").read_text(encoding="utf-8")
    mentioned = {
        name for name in re.findall(r"`([a-z_]+)`", prompt) if "_" in name and name in served | named
    }
    assert mentioned <= served
    assert {f"submit_{fact}" for fact in ("fixtures", "match_odds", "ratings")} <= served
