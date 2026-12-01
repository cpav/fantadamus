"""mvp-scoreline task 1.1 (R1.3, R1.5): each role's values, read when they're asked for, and where they
start."""

from __future__ import annotations

import pytest

from fantadamus.contracts.types import Role
from fantadamus.engine import constants
from fantadamus.engine.outfield import scoreline_values

VALUES = {"D": (0.31, 0.10), "C": (0.12, 0.24), "A": (0.07, 0.16)}


@pytest.mark.parametrize("role", ["D", "C", "A"])
def test_each_role_gets_its_values(monkeypatch: pytest.MonkeyPatch, role: Role) -> None:
    for each, (conceded, scored) in VALUES.items():
        monkeypatch.setattr(constants, f"CONCEDED_VOTE_{each}", conceded)
        monkeypatch.setattr(constants, f"SCORED_VOTE_{each}", scored)
    assert scoreline_values(role) == VALUES[role]


def test_a_keeper_gets_keeper_beta(monkeypatch: pytest.MonkeyPatch) -> None:
    """A keeper's vote already takes `KEEPER_BETA` for each goal conceded (method §A6), and nothing for his
    team's goals."""
    assert scoreline_values("P") == (constants.KEEPER_BETA, 0.0)
    monkeypatch.setattr(constants, "KEEPER_BETA", 0.2)
    assert scoreline_values("P") == (0.2, 0.0)


def test_the_values_start_at_0(start_values: None) -> None:
    """Their starting values, which the tests worked out by hand go back to: no value per goal, and the
    fixture term as the method had it."""
    assert [scoreline_values(role) for role in ("D", "C", "A")] == [(0.0, 0.0)] * 3
    assert constants.FIXTURE_EFFECT == 0.3
    assert constants.KEEPER_BETA == 0.35
