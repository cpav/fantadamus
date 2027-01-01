"""mvp-submissions R1.2, R2.4 (design C4): a refresh that meets the collector's publish half-way still ends
with the lake, whole."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from botocore.exceptions import ClientError

from fantadamus.lake import s3_lake
from fantadamus.lake.s3_lake import LakeCopy
from tests.aws_harness import BUCKET, aws
from tests.submissions_harness import NOON, tree

PREFIX = "home/lake"
TABLE = "silver/injuries/_table.json"
OLD, NEW = "silver/injuries/2026-12.old.parquet", "silver/injuries/2026-12.new.parquet"


class Meanwhile:
    """The S3 client, with something else happening just after a listing."""

    def __init__(self, client: Any, happens: Callable[[], None], times: int = 1) -> None:
        self.client, self.happens, self.times = client, happens, times
        self.fetched: list[str] = []

    def get_object(self, **asked: Any) -> Any:
        self.fetched.append(asked["Key"].removeprefix(f"{PREFIX}/"))
        return self.client.get_object(**asked)

    def get_paginator(self, name: str) -> Any:
        outer, real = self, self.client.get_paginator(name)

        class Pages:
            def paginate(self, **asked: Any) -> list[Any]:
                pages = list(real.paginate(**asked))
                if outer.times:
                    outer.times -= 1
                    outer.happens()
                return pages

        return Pages()


def _write(lake: Path, files: dict[str, bytes]) -> None:
    for name, data in files.items():
        (lake / name).parent.mkdir(parents=True, exist_ok=True)
        (lake / name).write_bytes(data)


def test_a_file_replaced_during_a_refresh_is_listed_again(tmp_path: Path) -> None:
    with aws() as s3:
        writer = LakeCopy(s3, BUCKET, PREFIX, tmp_path / "writer")
        _write(writer.local, {TABLE: b"names old", OLD: b"rows", "bronze/injuries/a.parquet": b"a"})
        writer.publish(NOON)

        def publishes() -> None:
            (writer.local / OLD).unlink()
            _write(writer.local, {TABLE: b"names new", NEW: b"rows and more"})
            writer.publish(NOON)

        client = Meanwhile(s3, publishes)
        reader = LakeCopy(client, BUCKET, PREFIX, tmp_path / "reader")
        assert reader.refresh()
        assert tree(reader.local) == tree(writer.local)
        assert client.fetched.count("bronze/injuries/a.parquet") == 1  # what was fetched is kept


def test_a_lake_that_never_settles_is_an_error(tmp_path: Path) -> None:
    with aws() as s3:
        writer = LakeCopy(s3, BUCKET, PREFIX, tmp_path / "writer")
        _write(writer.local, {TABLE: b"0"})
        writer.publish(NOON)
        written = [0]

        def publishes() -> None:
            written[0] += 1
            _write(writer.local, {TABLE: str(written[0]).encode()})
            writer.publish(NOON)

        reader = LakeCopy(Meanwhile(s3, publishes, times=100), BUCKET, PREFIX, tmp_path / "reader")
        with pytest.raises(ClientError):
            reader.refresh()
        assert written[0] == s3_lake.REFRESH_TRIES
