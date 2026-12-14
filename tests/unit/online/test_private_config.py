"""mvp-online R2.1 (design C2): the private configuration's example has placeholders only, and the tools read
the filled-in copy from outside the repository."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path
from typing import Any

import pytest
from scripts.tools import private_config

EXAMPLE = Path(__file__).resolve().parents[3] / "private.example.toml"
KEPT = {"eu-north-1", True, 10, ""}
"""The values the example may hold as they are: defaults, not secrets."""


def _values(node: Any) -> list[Any]:
    if isinstance(node, dict):
        return [value for item in node.values() for value in _values(item)]
    if isinstance(node, list):
        return [value for item in node for value in _values(item)]
    return [node]


def test_the_example_holds_placeholders_only() -> None:
    for value in _values(tomllib.loads(EXAMPLE.read_text(encoding="utf-8"))):
        assert value in KEPT or re.fullmatch(r"<[^<>@]+>", str(value)), value
    text = EXAMPLE.read_text(encoding="utf-8")
    assert not re.search(r"\b\d{12}\b", text), "no account ID"
    assert not re.search(r"[\w.+-]+@[\w-]+\.\w+", text), "no e-mail address"


def test_the_copy_is_read_from_the_variable_or_the_home(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    copy = tmp_path / "private.toml"
    copy.write_text('[budget]\namount = 5\nemail = "owner@example.org"\n', encoding="utf-8")
    monkeypatch.setenv("FANTADAMUS_PRIVATE_CONFIG", str(copy))
    assert private_config.load()["budget"] == {"amount": 5, "email": "owner@example.org"}


def test_a_missing_copy_says_where_it_was_looked_for(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FANTADAMUS_PRIVATE_CONFIG", str(tmp_path / "none.toml"))
    with pytest.raises(private_config.MissingConfigError, match=r"none\.toml"):
        private_config.load()


def test_a_placeholder_left_in_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    copy = tmp_path / "private.toml"
    copy.write_text(EXAMPLE.read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setenv("FANTADAMUS_PRIVATE_CONFIG", str(copy))
    with pytest.raises(private_config.MissingConfigError, match=r"budget\.email"):
        private_config.value(private_config.load(), "budget", "email")
