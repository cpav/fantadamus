"""The four Classic roles, in their order, and the word for each, written once (mvp-app R7.1)."""

from __future__ import annotations

from typing import Literal

Role = Literal["P", "D", "C", "A"]
"""Keeper (portiere), defender, midfielder (centrocampista), forward (attaccante)."""
ROLES: tuple[Role, ...] = ("P", "D", "C", "A")
"""In a lineup's order."""
ROLE_WORDS: dict[str, str] = {"P": "keeper", "D": "defender", "C": "midfielder", "A": "forward"}
"""By role code: answers index it with a role as their own rows type it."""
