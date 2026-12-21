"""Two leagues on `tests.lineup_harness`'s synthetic round, for `mvp-leagues`' acceptance tests: the round's
own league named Lega Uno, and Lega Due with its own rules and the same squad."""

from __future__ import annotations

import dataclasses
from typing import Any

from fantadamus.advice.alerts import Notify, check_player
from fantadamus.lake.calibration_store import CalibrationStore
from fantadamus.web.collector import CollectReport
from tests.alerts_harness import alerts
from tests.lineup_harness import LEAGUE, Round
from tests.xy_harness import classic_with, harness_app, harness_stores


async def call(here: Round, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
    result = await here.client.call_tool(tool, arguments)
    assert not result.is_error, result
    content: dict[str, Any] | None = result.structured_content
    assert content is not None
    return content


async def two_leagues(here: Round, **second: Any) -> None:
    """Name the round's league Lega Uno, and add Lega Due: Classic with `second`'s changes, the same squad."""
    assert (await call(here, "leagues", {"to": "Lega Uno"}))["status"] == "leagues"
    rules = classic_with(lineup=LEAGUE, **second)
    assert (await call(here, "set_league_rules", {"rules": rules, "league": "Lega Due"}))[
        "status"
    ] == "stored"
    squad = {"players": list(here.squad_names), "league": "Lega Due"}
    assert (await call(here, "set_squad", squad))["status"] == "stored"


def check_every_league(here: Round, report: CollectReport | None, notify: Notify) -> dict[str, str]:
    """The alert check of every league of the user, as the scheduled run does it."""
    stores = dataclasses.replace(
        harness_stores(here.store),
        decisions=here.log,
        calibration=CalibrationStore(here.store.root.parent / "calibration"),
    )
    app = harness_app(stores, here.clock, collect_log=here.collect_log, calibrating=False)
    return check_player(app.advisor, stores.leagues, "user-1", alerts(here), report, notify, rounds=500)
