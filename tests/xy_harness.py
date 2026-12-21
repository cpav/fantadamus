"""Shared by the `mvp-x-or-y` tests: synthetic pages, invented clubs, the tools on an in-process client."""

from __future__ import annotations

import contextlib
import datetime as dt
import json
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from mcp import Client
from mcp.types import CallToolResult

from fantadamus.advice.advisor import load_reading_list
from fantadamus.advice.app import App, Config, build_app
from fantadamus.advice.pages import PageReader
from fantadamus.contracts.league import EVENT_MEANINGS
from fantadamus.core.clock import Clock, fixed_clock
from fantadamus.core.clubs import Clubs
from fantadamus.lake.alert_log import AlertLog
from fantadamus.lake.calibration_store import CalibrationStore
from fantadamus.lake.collect_log import CollectLog
from fantadamus.lake.decision_log import DecisionLog
from fantadamus.lake.duckdb_store import LakeStore
from fantadamus.lake.files import LocalFiles
from fantadamus.lake.home import Stores
from fantadamus.lake.review_log import ReviewLog
from fantadamus.league.fielded import FieldedStore
from fantadamus.league.leagues import LeagueStore
from fantadamus.league.rules import CLASSIC, RulesStore
from fantadamus.league.squads import SquadStore
from fantadamus.mcp.server import AdvisorServer
from fantadamus.mcp.tools import register_tools
from fantadamus.web.collector import Collector, load_collector

ROOT = Path(__file__).resolve().parents[1]
PAGES = ROOT / "tests" / "fixtures" / "xy"
URL = "https://example.org/page"
NOW = dt.datetime(2026, 10, 26, 10, 0, tzinfo=dt.UTC)
_ROLE_OF = {"keeper": "P", "defender": "D", "midfielder": "C", "forward": "A"}
CLUBS = Clubs.from_toml(
    "".join(f'[clubs.{key}]\nname = "{key.title()}"\n' for key in ("alfa", "beta", "gamma", "delta"))
)
READING = load_reading_list(ROOT / "config" / "reading_list.toml")
COLLECTING = load_collector(ROOT / "config" / "reading_list.toml")


def page(name: str) -> dict[str, Any]:
    """A synthetic page from `tests/fixtures/xy/`, as Claude would submit it."""
    loaded: dict[str, Any] = json.loads((PAGES / f"{name}.json").read_text(encoding="utf-8"))
    return loaded


@dataclass
class SetClock:
    """A clock the test moves by setting `now`."""

    now: dt.datetime

    def __call__(self) -> dt.datetime:
        return self.now


def harness_stores(store: LakeStore) -> Stores:
    """Every store of a test's lake, each in its folder under the lake's root, as the tests keep them."""
    root = store.root
    return Stores(
        home=root,
        lake=store,
        rules=RulesStore(root / "league"),
        squads=SquadStore(root / "league"),
        fielded=FieldedStore(root / "league"),
        decisions=DecisionLog(root / "decisions"),
        collect_log=CollectLog(root / "collect"),
        robots=LocalFiles(root / "collect" / "robots"),
        reviews=ReviewLog(root / "reviews"),
        alerts=AlertLog(root / "alerts"),
        calibration=CalibrationStore(root / "calibration"),
        leagues=LeagueStore(root / "league"),
    )


def harness_app(
    stores: Stores,
    clock: Clock,
    hosts: Sequence[str] = ("example.org",),
    *,
    collector: Collector | None = None,
    collect_log: CollectLog | None = None,
    pages: PageReader | None = None,
    lineup_rounds: int = 500,
    calibrating: bool = True,
) -> App:
    """The application, built as `serve` builds it, offline but for the collector and page reader a test gives
    (mvp-app R4.1)."""
    config = Config(tuple(hosts), CLUBS, READING, COLLECTING, rounds=lineup_rounds)
    return build_app(
        stores,
        config,
        clock,
        transport=None,
        collector=collector,
        collect_log=collect_log,
        pages=pages,
        calibrating=calibrating,
    )


def harness_server(app: App, user: str = "user-1") -> AdvisorServer:
    """Every tool on `app`, registered as `serve` registers them, for `user`."""
    server = AdvisorServer(name="fantadamus-test")
    register_tools(server, app, lambda _context: user)
    return server


@contextlib.asynccontextmanager
async def tools(
    store: LakeStore,
    now: dt.datetime = NOW,
    hosts: Sequence[str] = ("example.org",),
    *,
    clock: Clock | None = None,
    collector: Collector | None = None,
    collect_log: CollectLog | None = None,
    lineup_rounds: int = 500,
) -> AsyncIterator[Client]:
    """The tools over `store`, accepting pages from `hosts`, as user `user-1`; league rules and the decision
    log are kept under the lake's root. With a `collector`, `compare_players` collects first."""
    app = harness_app(
        harness_stores(store),
        clock or fixed_clock(now),
        hosts,
        collector=collector,
        collect_log=collect_log,
        lineup_rounds=lineup_rounds,
    )
    async with Client(harness_server(app)) as client:
        yield client


async def send(
    client: Client, tool: str, payload: dict[str, Any], captured_at: dt.datetime, url: str = URL
) -> CallToolResult:
    """Call a submit tool the way Claude does: the payload and where and when the page was read."""
    return await client.call_tool(
        tool, {"payload": payload, "source_url": url, "captured_at": captured_at.isoformat()}
    )


def error_text(result: CallToolResult) -> str:
    assert result.is_error
    return " ".join(getattr(block, "text", "") for block in result.content)


def probable(outlet: str, **teams: dict[str, Any]) -> dict[str, Any]:
    """The synthetic probable lineup as `outlet` sees it, with `home_team` or `away_team` replaced."""
    payload = page("probable_lineup") | {"outlet": outlet}
    return payload | teams


def alfa_team(nove: str) -> dict[str, Any]:
    """Alfa's probable team with Alfa Nove as a `starter`, in a 50/50 `ballottaggio`, on the `bench` or
    `unavailable`. The eleven starters stay eleven."""
    team: dict[str, Any] = page("probable_lineup")["home_team"]
    if nove != "starter":
        team["starters"] = [name for name in team["starters"] if name != "Alfa Nove"] + ["Alfa Dodici"]
        team["ballottaggi"] = []
        team["bench"] = ["Alfa Tredici"]
    if nove == "ballottaggio":
        team["ballottaggi"] = [
            {"players": [{"name": "Alfa Nove", "percent": 50}, {"name": "Alfa Dodici", "percent": 50}]}
        ]
    elif nove in {"bench", "unavailable"}:
        team[nove].append("Alfa Nove")
    return team


WORDS = [
    "Uno",
    "Due",
    "Tre",
    "Quattro",
    "Cinque",
    "Sei",
    "Sette",
    "Otto",
    "Nove",
    "Dieci",
    "Undici",
    "Dodici",
    "Tredici",
    "Quattordici",
]
GAMMA_NOVE = {
    "player_id": 9003,
    "name": "Gamma Nove",
    "club": "Gamma",
    "role": "A",
    "mantra_role": "W",
    "appearances": 8,
    "rated_appearances": 7,
    "average_rating": 6.1,
    "goals": 2,
    "assists": 2,
    "yellow_cards": 1,
    "penalties_scored": 0,
    "penalties_taken": 0,
}


def lineup(home: str, away: str, outlet: str) -> dict[str, Any]:
    """A probable lineup where each club's players are `<Club> Uno` to `<Club> Quattordici`."""

    def team(club: str) -> dict[str, Any]:
        squad = [f"{club} {word}" for word in WORDS]
        return {"starters": squad[:11], "ballottaggi": [], "bench": squad[11:13], "unavailable": squad[13:]}

    return {"outlet": outlet, "home": home, "away": away, "home_team": team(home), "away_team": team(away)}


def odds_for(home: str, away: str) -> dict[str, Any]:
    return page("match_odds") | {"home": home, "away": away}


TEAM_TABLE = {
    "teams": [
        {"club": "Alfa", "played": 8, "goals_for": 14, "goals_against": 9},
        {"club": "Beta", "played": 8, "goals_for": 10, "goals_against": 11},
        {"club": "Gamma", "played": 8, "goals_for": 6, "goals_against": 10},
        {"club": "Delta", "played": 8, "goals_for": 10, "goals_against": 10},
    ]
}
TAKERS = {
    "clubs": [
        {"club": club, "takers": [f"{club} Nove", f"{club} Dieci"]}
        for club in ("Alfa", "Beta", "Gamma", "Delta")
    ]
}


async def collect(
    client: Client, captured_at: dt.datetime, *, facts: tuple[str, ...] = ("season", "round")
) -> None:
    """Submit the synthetic round: `season` is the profiles, table and takers; `round` the fixtures, two
    outlets' lineups and the odds of Alfa v Beta and Gamma v Delta."""
    submissions: list[tuple[str, dict[str, Any]]] = []
    if "season" in facts:
        submissions += [
            ("submit_player_season", page("player_season")),
            ("submit_player_season", GAMMA_NOVE),
            ("submit_team_season", TEAM_TABLE),
            ("submit_penalty_takers", TAKERS),
        ]
    if "fixtures" in facts or "round" in facts:
        submissions.append(("submit_fixtures", page("fixtures")))
    if "round" in facts:
        for home, away in (("Alfa", "Beta"), ("Gamma", "Delta")):
            submissions += [
                ("submit_probable_lineups", lineup(home, away, "Uno")),
                ("submit_probable_lineups", lineup(home, away, "Due")),
                ("submit_match_odds", odds_for(home, away)),
            ]
    for tool, payload in submissions:
        result = await send(client, tool, payload, captured_at)
        assert not result.is_error, (tool, result)


def classic_with(**changes: Any) -> dict[str, Any]:
    """Classic's table as the tool takes it, with some events' points changed: one value, or one per role.
    Anything else, such as `lineup`, goes in as given."""
    rows: list[dict[str, Any]] = []
    for row in CLASSIC.model_dump()["events"]:
        change = changes.get(row["event"])
        if change is None:
            rows.append(row)
        elif isinstance(change, dict):
            rows += [
                {"event": row["event"], "points": points, "roles": [_ROLE_OF[name]]}
                for name, points in change.items()
            ]
        else:
            rows.append(row | {"points": change})
    rest = {key: value for key, value in changes.items() if key not in EVENT_MEANINGS}
    return CLASSIC.model_dump() | rest | {"events": rows}


async def set_classic(client: Client, **changes: object) -> None:
    """Classic's rules, with `changes`, as a change to the user's one league."""
    result = await client.call_tool(
        "set_league_rules", {"rules": classic_with(**changes), "same_league": True}
    )
    assert not result.is_error, result


async def ask(
    client: Client, first: str = "Alfa Nove", second: str = "Gamma Nove", **options: object
) -> dict[str, Any]:
    """`compare_players` as Claude calls it; the structured result."""
    result = await client.call_tool("compare_players", {"first": first, "second": second, **options})
    assert not result.is_error, result
    content: dict[str, Any] | None = result.structured_content
    assert content is not None
    return content


def outlet_lineup(outlet: str, home: str = "Alfa", away: str = "Beta", **percents: float) -> dict[str, Any]:
    """An outlet's per-player start percentages for a match: each club's first eleven at 90, two on the bench
    at 10, the fourteenth unavailable. Keyword arguments set one player's percentage, e.g. `Alfa_Nove=55`."""

    def team(club: str) -> dict[str, Any]:
        squad = [f"{club} {word}" for word in WORDS]
        players = [
            {"name": name, "role": "A", "percent": percents.get(name.replace(" ", "_"), 90 if i < 11 else 10)}
            for i, name in enumerate(squad[:13])
        ]
        return {"players": players, "unavailable": squad[13:]}

    return {"outlet": outlet, "home": home, "away": away, "home_team": team(home), "away_team": team(away)}
