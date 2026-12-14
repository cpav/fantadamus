"""The private configuration: outside the repository, at $FANTADAMUS_PRIVATE_CONFIG or
~/.config/fantadamus/private.toml (structure.md). `private.example.toml` shows its keys, with placeholders
only."""

from __future__ import annotations

import os
import re
import tomllib
from pathlib import Path
from typing import Any

CONFIG_VAR = "FANTADAMUS_PRIVATE_CONFIG"
DEFAULT = Path.home() / ".config" / "fantadamus" / "private.toml"
_PLACEHOLDER = re.compile(r"<[^<>]*>")


class MissingConfigError(Exception):
    """The configuration, or a value in it, isn't there yet: what to fill in, and where."""


def path() -> Path:
    return Path(os.environ.get(CONFIG_VAR) or DEFAULT)


def load() -> dict[str, Any]:
    where = path()
    try:
        return tomllib.loads(where.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise MissingConfigError(
            f"no private configuration at {where}: copy private.example.toml there"
        ) from error


def value(config: dict[str, Any], section: str, key: str) -> Any:
    """One value, refused if it's missing or still the example's placeholder."""
    found = config.get(section, {}).get(key)
    if found is None or (isinstance(found, str) and _PLACEHOLDER.fullmatch(found)):
        raise MissingConfigError(f"fill in {section}.{key} in {path()}")
    return found
