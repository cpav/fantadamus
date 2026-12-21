"""mvp-app AT-3 (R3.1, R3.2; design C3): `mcp/` holds the server and the tools, and only `serve` uses it; each
tool asks the application."""

from __future__ import annotations

import ast
import inspect
from pathlib import Path

from fantadamus.mcp import tools

SRC = Path(__file__).resolve().parents[3] / "src" / "fantadamus"
TOOL_MODULES = [
    "cards",
    "collect",
    "compare",
    "league",
    "leagues",
    "lineup",
    "outlook",
    "pages",
    "review",
    "squad",
    "submit",
]


def test_at3_mcp_holds_the_server_and_the_tools() -> None:
    found = {path.relative_to(SRC / "mcp").as_posix() for path in (SRC / "mcp").rglob("*.py")}
    assert found == {
        "__init__.py",
        "server.py",
        "http.py",  # the same server over HTTP, behind the players' keys (mvp-online C4)
        "keys.py",
        "endpoint.py",
        "tools/__init__.py",
        *(f"tools/{name}.py" for name in TOOL_MODULES),
    }


def _imports_mcp(path: Path) -> bool:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = [alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names]
    names += [node.module or "" for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)]
    return any(name == "fantadamus.mcp" or name.startswith("fantadamus.mcp.") for name in names)


def test_at3_nothing_outside_mcp_uses_it_but_serve() -> None:
    users = {
        path.relative_to(SRC).as_posix()
        for path in SRC.rglob("*.py")
        if not path.relative_to(SRC).as_posix().startswith("mcp/") and _imports_mcp(path)
    }
    assert users == {"cli/__main__.py"}


def test_at3_each_tool_module_registers_on_the_application() -> None:
    for name in TOOL_MODULES:
        module = getattr(tools, name)
        parameters = list(inspect.signature(module.register).parameters)
        assert parameters[:2] == ["server", "app"], name
        top = [
            node.name
            for node in ast.parse(inspect.getsource(module)).body
            if isinstance(node, ast.FunctionDef)
        ]
        assert top == ["register"], name
