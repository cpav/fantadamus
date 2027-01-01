"""mvp-online R4.8 (design C3): a copy of `silver/` alone is only ever read. Publishing deletes from S3 what a
copy lacks, and a rebuild without records would empty its table, so such a copy refuses both; the collector
still stores every record."""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from fantadamus.domains.availability.silver import INJURIES
from fantadamus.domains.facts import Submission, rebuild, submit, submit_many, submit_once
from fantadamus.lake.duckdb_store import LakeStore, SilverOnlyError
from fantadamus.lake.home import Stores
from fantadamus.lake.s3_lake import LakeCopy
from tests.aws_harness import BUCKET, aws
from tests.integration.online.test_collector import a_home
from tests.submissions_harness import NOON, ONLINE, Collector, injury, names, published, records, tree
from tests.xy_harness import CLUBS

LAKE = "home/lake"
MINUTE = dt.timedelta(minutes=1)


def _event(name: str, minute: int = 0) -> dict[str, Any]:
    given = injury(name, NOON + minute * MINUTE) | {"published_at": None}
    return {"submit": {"tool": "submit_injuries", "submitted_by": "friend", **given}}


def _on_s3(s3: Any) -> dict[str, str]:
    found = s3.list_objects_v2(Bucket=BUCKET, Prefix=f"{LAKE}/").get("Contents", [])
    return {item["Key"]: item["ETag"] for item in found}


def test_a_silver_only_copy_refuses_to_publish(tmp_path: Path) -> None:
    with a_home(tmp_path) as (s3, env):
        Collector(s3, env | ONLINE, tmp_path).run(_event("Rossi"))
        before = _on_s3(s3)
        copy = LakeCopy(s3, BUCKET, LAKE, tmp_path / "endpoint", silver_only=True)
        for refreshed in (False, True):
            if refreshed:
                assert copy.refresh()
            with pytest.raises(SilverOnlyError):
                copy.publish(NOON)
            with pytest.raises(SilverOnlyError):
                copy.publish(NOON, always_mark=True)
        assert _on_s3(s3) == before
        assert any("/bronze/" in key for key in before)


_PAGE: dict[str, Any] = {
    "source_url": "https://example.org/injuries",
    "captured_at": NOON,
    "allowed_hosts": ("example.org",),
    "clock": lambda: NOON,
    "clubs": CLUBS,
}
_GIVEN = _PAGE | {"published_at": None}


def _payload() -> Any:
    return INJURIES.contract.model_validate(injury(club="Alfa")["payload"])


STORES: dict[str, Callable[[LakeStore], object]] = {
    "rebuild": lambda store: rebuild(store, INJURIES, CLUBS),
    "submit": lambda store: submit(store, INJURIES, _payload(), submitted_by="owner", **_GIVEN),
    "submit_once": lambda store: submit_once(store, INJURIES, _payload(), submitted_by="owner", **_GIVEN),
    "submit_many": lambda store: submit_many(
        store, INJURIES, [Submission(_payload())], submitted_by="collector", **_PAGE
    ),
    "records": lambda store: store.read_bronze(INJURIES.source),
    "recent news": lambda store: store.received(INJURIES.source, NOON, NOON),
}


@pytest.mark.parametrize("asked", STORES)
def test_a_silver_only_lake_is_only_read(tmp_path: Path, asked: str) -> None:
    """Each way to store, rebuild or open bronze fails, and the table keeps its rows and files."""
    with a_home(tmp_path) as (s3, env):
        Collector(s3, env | ONLINE, tmp_path).run(_event("Rossi"))
        copy = LakeCopy(s3, BUCKET, LAKE, tmp_path / "endpoint", silver_only=True)
        copy.refresh()
        before = tree(copy.local)
        with pytest.raises(SilverOnlyError):
            STORES[asked](Stores.online(s3, BUCKET, "home", copy).lake)
        assert tree(copy.local) == before
        assert names(copy.local) == ["Rossi"]


def test_the_collector_has_every_record_at_hand(tmp_path: Path) -> None:
    """A new container of it knows every record, holds the one it stored, and keeps them all on S3
    (mvp-cold-start R3.1)."""
    with a_home(tmp_path) as (s3, env):
        collector = Collector(s3, env | ONLINE, tmp_path)
        collector.run(_event("Rossi"))
        before = set(_on_s3(s3))
        collector.container += 1
        collector.run(_event("Neri", 1))
        held, lake = tree(collector.lake), tree(published(s3, tmp_path / "s3"))
        assert len(records(tmp_path / "s3")) == 2
        assert held.items() < lake.items()
        assert len([name for name in lake if name not in held]) == 1  # the record it had no need of
        assert {key for key in before if "/bronze/" in key} < set(_on_s3(s3))


def test_an_earlier_whole_copys_state_loses_nothing(tmp_path: Path) -> None:
    """A folder where a whole copy was made, its state listing bronze. The silver-only copy made there has the
    newest silver and removes no record; and a whole copy made there again deletes nothing from S3."""
    with a_home(tmp_path) as (s3, env):
        collector, folder = Collector(s3, env | ONLINE, tmp_path), tmp_path / "one"
        collector.run(_event("Rossi"))
        LakeCopy(s3, BUCKET, LAKE, folder).refresh()
        collector.run(_event("Neri", 1))
        before = _on_s3(s3)
        silver = LakeCopy(s3, BUCKET, LAKE, folder, silver_only=True)
        assert silver.refresh()
        assert names(folder) == ["Neri", "Rossi"]
        assert len(records(folder)) == 1  # the earlier copy's, left where it was
        whole = LakeCopy(s3, BUCKET, LAKE, folder)
        whole.refresh()
        assert len(records(folder)) == 2
        whole.publish(NOON)
        assert _on_s3(s3) == before


def test_a_start_asks_s3_for_no_more_as_bronze_grows(tmp_path: Path) -> None:
    with aws() as s3:
        writer = LakeCopy(s3, BUCKET, LAKE, tmp_path / "writer")
        asked: list[int] = []
        for size in (1, 40):
            for index in range(size):
                record = writer.local / "bronze" / "injuries" / f"{index}.parquet"
                record.parent.mkdir(parents=True, exist_ok=True)
                record.write_bytes(b"a record")
            table = writer.local / "silver" / "injuries" / "_table.json"
            table.parent.mkdir(parents=True, exist_ok=True)
            table.write_bytes(b"a table")
            writer.publish(NOON)
            calls: list[str] = []
            s3.meta.events.register("before-call.s3", lambda calls=calls, **_: calls.append("call"))
            LakeCopy(s3, BUCKET, LAKE, tmp_path / f"reader-{size}", silver_only=True).refresh()
            asked.append(len(calls))
        assert asked[1] == asked[0] == 3  # the marker, one listing, the table
