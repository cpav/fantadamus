"""The MCP tools' schemas, made once per process (mvp-gate R5.2, design C6).

The MCP library builds a tool's argument model and its JSON schemas from the function's signature each time a
server registers it, and a test that goes through the tools registers twenty: most of its set-up. A test's
tools are new closures over its own `Advisor`, with the same code and so the same schemas. While the test
session runs, the first tool built for each code is kept, and every later registration gets a copy holding its
own function. Nothing outside the tests uses it; `tests/integration/gate/test_copied_round.py` checks that a
cached tool lists exactly as a fresh one does."""

from __future__ import annotations

import contextlib
from collections.abc import Callable, Iterator
from typing import Any

from mcp.server.mcpserver.tools.base import Tool

_ORIGINAL: Callable[..., Tool] = Tool.__dict__["from_function"].__func__
_CACHE: dict[str, Tool] = {}
_ENABLED = [True]


def _key(fn: Callable[..., Any], args: tuple[Any, ...], kwargs: dict[str, Any]) -> str:
    return repr((fn.__code__, fn.__defaults__, fn.__kwdefaults__, args, sorted(kwargs.items())))


def from_function(cls: type[Tool], fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Tool:
    """`Tool.from_function`, made once for each function's code and copied with this function."""
    if not _ENABLED[0]:
        return _ORIGINAL(cls, fn, *args, **kwargs)
    key = _key(fn, args, kwargs)
    tool = _CACHE.get(key)
    if tool is None:
        tool = _CACHE[key] = _ORIGINAL(cls, fn, *args, **kwargs)
    return tool.model_copy(update={"fn": fn})


def cached() -> int:
    """How many tools the cache holds."""
    return len(_CACHE)


@contextlib.contextmanager
def disabled() -> Iterator[None]:
    """Every tool built afresh, as outside the tests."""
    _ENABLED[0] = False
    try:
        yield
    finally:
        _ENABLED[0] = True
