"""AT-4: one player with two leagues and one piece of news that changes one league's call: one alert,
naming that league; with a league whose check fails beside it, the other is still checked (mvp-leagues
R4.3, R4.4)."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest

from tests.alerts_harness import IN_WINDOW, Shown, benchable, collect_officials
from tests.leagues_harness import check_every_league, two_leagues
from tests.lineup_harness import Round, a_round

pytestmark = pytest.mark.anyio


async def _benched_in_lega_due(here: Round) -> str:
    """The official lineups out an hour before the check, Lega Due's lineup told then, and the one of its
    starters the run will bench."""
    await two_leagues(here)
    collect_officials(here, IN_WINDOW - dt.timedelta(hours=1))
    name: str = benchable((await here.ask(league="Lega Due"))["lineup"])["name"]
    return name


async def test_at4_one_alert_naming_the_league_whose_call_changed(tmp_path: Path) -> None:
    async with a_round(tmp_path) as here:
        benched = await _benched_in_lega_due(here)
        shown = Shown()
        checked = check_every_league(here, collect_officials(here, IN_WINDOW, benched=[benched]), shown)
    [(title, _subtitle, text)] = shown.sent
    assert title == "Fantadamus · Lega Due · Round 10"
    assert benched in text
    assert checked["user-1"].startswith("Round 10's call kept to compare with: no lineup was told")
    assert checked["user-1--2"].startswith("Alert sent")


async def test_at4_a_failing_league_leaves_the_others_checked(tmp_path: Path) -> None:
    async with a_round(tmp_path) as here:
        benched = await _benched_in_lega_due(here)
        (Path(here.store.root) / "league" / "user-1.json").write_text("not rules\n", encoding="utf-8")
        shown = Shown()
        checked = check_every_league(here, collect_officials(here, IN_WINDOW, benched=[benched]), shown)
    assert checked["user-1"].startswith("the check failed")
    assert checked["user-1--2"].startswith("Alert sent")
    assert len(shown.sent) == 1
