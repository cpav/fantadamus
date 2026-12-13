"""mvp-app R5.3 (design C8): each silver table's SQL comes from its row model, column for column as it was
written by hand."""

from __future__ import annotations

import datetime as dt
from typing import Any, Literal

import pytest
from pydantic import BaseModel

from fantadamus.domains.facts import Domain
from fantadamus.domains.tables import DOMAINS
from fantadamus.lake.duckdb_store import Table


@pytest.mark.parametrize("domain", DOMAINS, ids=lambda domain: domain.table.name)
def test_each_table_is_its_row_model(domain: Domain[Any, Any]) -> None:
    table = domain.table
    derived = Table.of(table.name, domain.row)
    assert derived.name == table.name
    assert derived.columns == table.columns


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
    sql = Table.of("example", Example).create_sql
    assert sql.startswith("CREATE TEMP TABLE example (count BIGINT, ")
    assert sql.endswith(", maybe BIGINT, names VARCHAR[])")
