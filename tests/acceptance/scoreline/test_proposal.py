"""mvp-scoreline AT-7 (R3.5): the proposal lists each role's two values, each checked on its own before
kickoff as well as held out, and `KEEPER_BETA` on its own, each with its evidence and checks; it changes
nothing. A role whose values are approved drops the fixture term, so `FIXTURE_EFFECT` isn't listed (the
owner's amendment of 2026-12-01)."""

from __future__ import annotations

import datetime as dt
import re
from pathlib import Path
from typing import Any

import pytest

from fantadamus.domains.recalibration import propose, render_proposal
from fantadamus.engine import constants
from fantadamus.lake.decision_log import LoggedPlayer
from tests.acceptance.scoreline.test_fit import kickoff
from tests.cameos_rows import flat
from tests.lineup_harness import CLUBS, LINES, a_round, player_id
from tests.scoreline_rows import VALUES, starts

pytestmark = pytest.mark.usefixtures("start_values")

MADE = dt.datetime(2026, 12, 1, 18, 0, tzinfo=dt.UTC)
ROOT = Path(__file__).resolve().parents[3]
NAMES = [
    "CONCEDED_VOTE_D",
    "SCORED_VOTE_D",
    "CONCEDED_VOTE_C",
    "SCORED_VOTE_C",
    "CONCEDED_VOTE_A",
    "SCORED_VOTE_A",
    "KEEPER_BETA",
]


def test_at7_the_set_and_keeper_beta_listed() -> None:
    today = {name: getattr(constants, name) for name in [*NAMES, "FIXTURE_EFFECT"]}
    # 1,536 rated players whose match's score is known; forwards' ratings don't move with the score at all
    rows = starts(range(1, 9), 48, values=dict(VALUES, A=(0.0, 0.0)))
    proposal = propose(
        {11: [flat(11, 0, 1, rated=True)]},
        [],
        [],
        made_at=MADE,
        scorelines=rows,
        kickoff=[*kickoff(7, follows_the_score=True), *kickoff(8, follows_the_score=True)],
    )
    listed = {value.name: value for value in proposal.scoreline}
    assert list(listed) == NAMES
    assert listed["CONCEDED_VOTE_D"].check.proposed, listed["CONCEDED_VOTE_D"].check.why
    assert listed["CONCEDED_VOTE_D"].new == pytest.approx(0.35, abs=0.05)
    forwards = listed["CONCEDED_VOTE_A"]
    assert forwards.slope is not None, "fitted, and listed with its fit"
    assert (forwards.new, forwards.check.proposed) == (0.0, False)
    assert forwards.check.why.startswith("it doesn't improve where it wasn't fitted")
    assert listed["KEEPER_BETA"].old == 0.35
    assert listed["KEEPER_BETA"].new == pytest.approx(0.15, abs=0.05)
    assert {name: getattr(constants, name) for name in [*NAMES, "FIXTURE_EFFECT"]} == today, (
        "it changes nothing"
    )

    lines = render_proposal(proposal).splitlines()
    assert "The vote follows the score (mvp-scoreline)" in lines
    assert "CONCEDED_VOTE_D: proposed: it improves wherever it was held out, before kickoff" in lines
    assert not any(line.startswith("FIXTURE_EFFECT") for line in lines)
    assert any(line.startswith("  held out before kickoff, round 7: squared error ") for line in lines)
    assert any("a role whose values are approved drops the fixture term" in line for line in lines)


def _entries() -> list[str]:
    """The calibration log's entries, newest first."""
    return (ROOT / "docs" / "calibration-log.md").read_text(encoding="utf-8").split("\n## ")[1:]


def _values(entry: str) -> dict[str, tuple[str, str]]:
    """Each value an entry changed, from what and to what."""
    return {
        name: (old.strip(), new.strip())
        for name, old, new in re.findall(r"^\| `([A-Z_]+)` \| ([^|]+) \| ([^|]+) \|", entry, re.MULTILINE)
    }


def _shipped() -> dict[str, float]:
    """The values as `engine/constants.py` ships them: this module's tests run on the starting values."""
    source = (ROOT / "src" / "fantadamus" / "engine" / "constants.py").read_text(encoding="utf-8")
    return {
        name: float(value) for name, value in re.findall(r"^([A-Z_]+) = ([0-9.]+)\b", source, re.MULTILINE)
    }


def test_at7_the_log_has_the_values() -> None:
    """mvp-scoreline task 6.3 (R3.5; the owner's amendment of 2026-12-01): the newest entry that names the
    values has the defenders' two in `engine/constants.py`, on what evidence, what they move and what they
    leave alone; the other roles' values and `KEEPER_BETA` stay as they were, and so does `FIXTURE_EFFECT`."""
    shipped = _shipped()
    entry = next(entry for entry in _entries() if "CONCEDED_VOTE_D" in _values(entry))
    assert entry.startswith("2026-12-01: rounds 1 to 13")
    assert _values(entry) == {
        "CONCEDED_VOTE_D": ("0.000", f"{shipped['CONCEDED_VOTE_D']:.3f}"),
        "SCORED_VOTE_D": ("0.000", f"{shipped['SCORED_VOTE_D']:.3f}"),
    }
    assert (shipped["CONCEDED_VOTE_D"], shipped["SCORED_VOTE_D"]) == (0.31, 0.112)
    assert "2844 rated players whose match's score is known" in entry
    for heading in ("### What it moves", "### Not changed"):
        assert heading in entry
    unchanged = entry.split("### Not changed")[1]
    for name in ("CONCEDED_VOTE_C", "CONCEDED_VOTE_A", "KEEPER_BETA", "FIXTURE_EFFECT"):
        assert f"`{name}`" in unchanged, name
    others = ("CONCEDED_VOTE_C", "SCORED_VOTE_C", "CONCEDED_VOTE_A", "SCORED_VOTE_A")
    assert [shipped[name] for name in others] == [0.0] * 4
    assert (shipped["FIXTURE_EFFECT"], shipped["KEEPER_BETA"]) == (0.3, 0.35)


def test_at7_without_scores_nothing_is_listed() -> None:
    """A lake whose ratings have no score yet proposes nothing of this slice."""
    proposal = propose({11: [flat(11, 0, 1, rated=True)]}, [], [], made_at=MADE)
    assert proposal.scoreline == []
    assert "The vote follows the score (mvp-scoreline)" not in render_proposal(proposal).splitlines()


def _shape(answer: Any) -> Any:
    """Every key an answer has, at every depth, without its values: a value that may be None, such as a
    formation call's ceiling, is the same shape either way."""
    if isinstance(answer, dict):
        return {key: _shape(value) for key, value in answer.items()}
    if isinstance(answer, list):
        return [_shape(item) for item in answer[:1]]
    return "value"


async def _round(tmp_path: Path) -> tuple[dict[str, Any], dict[str, Any], dict[int, LoggedPlayer]]:
    """The lineup, a card, and what the lineup logged for each player of the squad."""
    async with a_round(tmp_path) as here:
        lineup = await here.ask()
        card = await here.client.call_tool("match_card", {"club": "Alfa"})
        decision = next(found for found in here.log.read() if found.kind == "lineup")
    assert card.structured_content is not None
    return lineup, card.structured_content, {player.player_id: player for player in decision.players}


@pytest.mark.anyio
async def test_at7_what_it_moves(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """mvp-scoreline task 6.4 (R3.6): the defenders' approved values move defenders' values and nothing else:
    no chance of starting, no other role's value; the card gives each side's defence line; every answer keeps
    its shape."""
    shipped = _shipped()
    for name in ("CONCEDED_VOTE_D", "SCORED_VOTE_D"):
        monkeypatch.setattr(constants, name, shipped[name])
    approved, approved_card, now = await _round(tmp_path / "approved")
    for name in ("CONCEDED_VOTE_D", "SCORED_VOTE_D"):
        monkeypatch.setattr(constants, name, 0.0)
    started, started_card, was = await _round(tmp_path / "started")

    assert _shape(approved) == _shape(started)
    assert _shape(approved_card) == _shape(started_card)
    roles = {player_id(club, word): role for club in CLUBS for word, (role, _) in LINES.items()}
    defenders = [id for id in now if roles[id] == "D"]
    assert defenders
    assert any(now[id].key != pytest.approx(was[id].key) for id in defenders), "a defender's value moves"
    for id in now:
        assert now[id].p_start == was[id].p_start
        if roles[id] != "D":
            assert now[id].key == pytest.approx(was[id].key), id

    def lines(card: dict[str, Any]) -> list[float | None]:
        return [card["card"]["numbers"][side]["defence_scoreline"] for side in ("home", "away")]

    assert all(line is not None for line in lines(approved_card))
    assert any(line != 0 for line in lines(approved_card)), "the card's defence line follows the values"
    assert lines(started_card) == [0.0, 0.0]
