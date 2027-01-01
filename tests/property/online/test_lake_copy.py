"""mvp-online P4 (R3.3, R4.8): whatever the lake on S3 holds, a whole copy after a refresh has the same files,
byte for byte, and the endpoint's the same silver files and nothing else; and with the marker unmoved, a
refresh copies nothing."""

from __future__ import annotations

import datetime as dt
import itertools
import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from fantadamus.lake.s3_lake import LakeCopy
from tests.aws_harness import BUCKET, aws
from tests.hypothesis_profiles import disk_bound

AT = dt.datetime(2026, 12, 14, 12, tzinfo=dt.UTC)
NAMES = st.sampled_from(
    [
        "layout.json",
        "bronze/fixtures/a.parquet",
        "silver/fixtures/_table.json",
        "silver/fixtures/2026-12.x.parquet",
    ]
)
LAKES = st.dictionaries(NAMES, st.binary(max_size=40), max_size=4)
FOLDERS = itertools.count()


def _tree(root: Path) -> dict[str, bytes]:
    files = (path for path in root.rglob("*") if path.is_file() and not path.name.startswith("."))
    return {path.relative_to(root).as_posix(): path.read_bytes() for path in files}


@pytest.fixture(scope="module")
def client() -> Iterator[Any]:
    """One `moto` S3 for every example, as P1 does: starting it for each of 500 examples overran the thorough
    run's two minutes (2026-12-16). Each example gets a lake of its own instead."""
    with aws() as made:
        yield made


@disk_bound
@given(first=LAKES, second=LAKES)
def test_p4_the_copy_is_the_lake(client: Any, first: dict[str, bytes], second: dict[str, bytes]) -> None:
    lake_prefix = f"home/lake-{next(FOLDERS)}"
    with tempfile.TemporaryDirectory() as folder:
        writer = LakeCopy(client, BUCKET, lake_prefix, Path(folder) / "writer")
        reader = LakeCopy(client, BUCKET, lake_prefix, Path(folder) / "reader")
        silver = LakeCopy(client, BUCKET, lake_prefix, Path(folder) / "silver", silver_only=True)
        kept = {name: data for name, data in first.items() if name.startswith("bronze/")}
        for lake in (first, second | kept):  # a record is never changed (mvp-cold-start R3.4)
            for name in _tree(writer.local):
                (writer.local / name).unlink()
            for name, data in lake.items():
                (writer.local / name).parent.mkdir(parents=True, exist_ok=True)
                (writer.local / name).write_bytes(data)
            writer.publish(AT)
            for copy in (reader, silver):
                copy.refresh()
                assert copy.refresh() is False  # the marker hasn't moved
            assert _tree(reader.local) == lake
            in_silver = {name: data for name, data in lake.items() if name.startswith("silver/")}
            assert _tree(silver.local) == in_silver
