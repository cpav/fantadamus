"""A result's field that is left out while unset, so that an answer that doesn't use it stays as it was
(mvp-leagues R5.2)."""

from __future__ import annotations

from typing import Any

from pydantic import Field


def unset(value: object) -> bool:
    return value is None


def optional() -> Any:
    """A field that defaults to None and is left out of the result while it is."""
    return Field(default=None, exclude_if=unset)
