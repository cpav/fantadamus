"""mvp-online R3.3 (design C3): a cold copy of the lake is fetched in parallel. On the first deploy the
endpoint copied 2,170 objects one at a time at start-up and never became ready within its 60 seconds
(2026-12-15)."""

from __future__ import annotations

import io
import threading
from pathlib import Path
from typing import Any

from fantadamus.lake import s3_lake
from fantadamus.lake.s3_lake import MARKER, LakeCopy

OBJECTS = {f"silver/table_{index}/2026-12.parquet": f"rows {index}".encode() for index in range(20)}


class Client:
    """A bucket whose first two lake files each wait for the other: fetched one at a time, never done."""

    def __init__(self) -> None:
        self.both = threading.Barrier(2, timeout=5)

    def get_paginator(self, _name: str) -> Any:
        contents = [{"Key": f"home/lake/{key}", "ETag": f'"{key}"'} for key in OBJECTS]
        contents.append({"Key": f"home/lake/{MARKER}", "ETag": '"m"'})
        return type("Pages", (), {"paginate": lambda _self, **_kw: [{"Contents": contents}]})()

    def get_object(self, **asked: str) -> dict[str, Any]:
        relative = asked["Key"].removeprefix("home/lake/")
        if relative == MARKER:
            return {"Body": io.BytesIO(b'{"at": "2026-12-15T18:00:00Z"}')}
        if relative == next(iter(OBJECTS)) or relative == list(OBJECTS)[1]:
            self.both.wait()
        return {"Body": io.BytesIO(OBJECTS[relative])}


def test_a_cold_copy_fetches_its_objects_in_parallel(tmp_path: Path) -> None:
    copy = LakeCopy(Client(), "bucket", "home/lake", tmp_path / "lake")
    assert copy.refresh()
    for relative, body in OBJECTS.items():
        assert (tmp_path / "lake" / relative).read_bytes() == body


def test_the_s3_client_keeps_a_connection_for_each_fetch() -> None:
    """boto3 keeps 10 connections by default: more fetches than that would wait for one."""
    assert vars(s3_lake.S3_POOL)["max_pool_connections"] >= s3_lake.FETCHERS
    for module in (
        "fantadamus/mcp/endpoint.py",
        "fantadamus/cli/lambda_collect.py",
        "fantadamus/lake/home.py",
    ):
        source = (Path(s3_lake.__file__).parents[1] / module.removeprefix("fantadamus/")).read_text(
            encoding="utf-8"
        )
        assert 'client("s3", config=S3_POOL)' in source, module
