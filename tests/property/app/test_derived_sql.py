"""mvp-app R5.3 (design C8, P3): each silver table's SQL comes from its row model: one column per field, in
order, with the mapped type; and each table is, column for column, what was written by hand before."""

from __future__ import annotations

import datetime as dt
from typing import Any, Literal

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import BaseModel, create_model

from fantadamus.domains.facts import Domain
from fantadamus.domains.tables import DOMAINS
from fantadamus.lake.duckdb_store import Table

PROVENANCE = "source_url VARCHAR, captured_at TIMESTAMPTZ, content_sha256 VARCHAR, "
BY_HAND = {
    "fixtures": "round BIGINT, home VARCHAR, away VARCHAR, kickoff_at TIMESTAMPTZ",
    "other_fixtures": "competition VARCHAR, home VARCHAR, away VARCHAR, kickoff_at TIMESTAMPTZ",
    "match_odds": "home VARCHAR, away VARCHAR, bookmaker VARCHAR, p_home DOUBLE, p_draw DOUBLE, "
    "p_away DOUBLE, p_over DOUBLE, p_btts DOUBLE",
    "probable_lineups": "home VARCHAR, away VARCHAR, outlet VARCHAR, club VARCHAR, name VARCHAR, "
    "status VARCHAR, share DOUBLE, contest BIGINT",
    "outlet_lineups": "home VARCHAR, away VARCHAR, outlet VARCHAR, club VARCHAR, name VARCHAR, role VARCHAR, "
    "percent DOUBLE, unavailable BOOLEAN",
    "official_lineups": "home VARCHAR, away VARCHAR, club VARCHAR, name VARCHAR, status VARCHAR, "
    "unnamed_starters BIGINT",
    "injuries": "club VARCHAR, name VARCHAR, kind VARCHAR, body_part VARCHAR, back_from DATE, "
    "back_until DATE, to_be_assessed BOOLEAN",
    "suspensions": "club VARCHAR, name VARCHAR, status VARCHAR, round BIGINT",
    "player_season": "player_id BIGINT, name VARCHAR, club VARCHAR, role VARCHAR, mantra_role VARCHAR, "
    "appearances BIGINT, rated_appearances BIGINT, average_rating DOUBLE, goals BIGINT, assists BIGINT, "
    "yellow_cards BIGINT, penalties_scored BIGINT, penalties_taken BIGINT, goals_conceded BIGINT, "
    "fantasy_average DOUBLE, penalties_saved BIGINT, red_cards BIGINT",
    "team_season": "club VARCHAR, played BIGINT, goals_for BIGINT, goals_against BIGINT, wins BIGINT, "
    "draws BIGINT, losses BIGINT, form VARCHAR",
    "penalty_takers": "club VARCHAR, rank BIGINT, name VARCHAR",
    "match_ratings": "round BIGINT, home VARCHAR, away VARCHAR, club VARCHAR, name VARCHAR, role VARCHAR, "
    "came_on BOOLEAN, minutes BIGINT, desk VARCHAR, rating DOUBLE, goals BIGINT, home_goals BIGINT, "
    "away_goals BIGINT",
}
"""Each table's columns as written by hand until mvp-app, under its name now; `season_stats` has
`player_season`'s."""
BY_HAND["season_stats"] = BY_HAND["player_season"]


@pytest.mark.parametrize("domain", DOMAINS, ids=lambda domain: domain.table.name)
def test_each_table_is_what_was_written_by_hand(domain: Domain[Any, Any]) -> None:
    name = domain.table.name
    assert domain.table.create_sql == f"CREATE TEMP TABLE {name} ({PROVENANCE}{BY_HAND[name]})"


MAPPED: list[tuple[object, str]] = [
    (bool, "BOOLEAN"),
    (int, "BIGINT"),
    (float, "DOUBLE"),
    (str, "VARCHAR"),
    (dt.datetime, "TIMESTAMPTZ"),
    (dt.date, "DATE"),
    (bool | None, "BOOLEAN"),
    (int | None, "BIGINT"),
    (float | None, "DOUBLE"),
    (str | None, "VARCHAR"),
    (dt.datetime | None, "TIMESTAMPTZ"),
    (dt.date | None, "DATE"),
    (list[int], "BIGINT[]"),
    (list[str], "VARCHAR[]"),
    (list[float], "DOUBLE[]"),
    (Literal["a", "b"], "VARCHAR"),
]
"""Every kind of annotation the row models use, with its column type."""
_FIELDS = st.lists(
    st.tuples(st.from_regex(r"[a-z]{1,8}", fullmatch=True), st.sampled_from(MAPPED)),
    min_size=1,
    max_size=8,
    unique_by=lambda field: field[0],
)


@given(fields=_FIELDS)
def test_p3_one_column_per_field_in_order_with_its_type(fields: list[tuple[str, tuple[object, str]]]) -> None:
    model: dict[str, Any] = {f"c_{name}": (kind, ...) for name, (kind, _) in fields}
    row = create_model("Row", **model)
    expected = ", ".join(f"c_{name} {sql}" for name, (_, sql) in fields)
    assert Table.of("rows", row).create_sql == f"CREATE TEMP TABLE rows ({expected})"


class Example(BaseModel):
    count: int
    share: float
    name: str
    kind: Literal["a", "b"]
    flag: bool
    at: dt.datetime
    day: dt.date
    maybe: int | None = None
    names: list[str] = []


def test_each_type_has_its_column() -> None:
    assert Table.of("example", Example).columns == {
        "count": "BIGINT",
        "share": "DOUBLE",
        "name": "VARCHAR",
        "kind": "VARCHAR",
        "flag": "BOOLEAN",
        "at": "TIMESTAMPTZ",
        "day": "DATE",
        "maybe": "BIGINT",
        "names": "VARCHAR",  # what `columns` reads; the statement says VARCHAR[]
    }
