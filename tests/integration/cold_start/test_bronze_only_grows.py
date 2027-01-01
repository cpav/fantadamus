"""mvp-cold-start R2.3, R3.4 (design C2, C3): whatever state a collector's copy is in, publishing never
deletes or replaces a record on S3; and the code before this one and this one can follow each other."""

from __future__ import annotations

import contextlib
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from fantadamus.lake.s3_lake import LakeCopy, RecordsError
from tests.aws_harness import BUCKET
from tests.cold_start_harness import (
    BRONZE,
    LAKE,
    MINUTE,
    Watched,
    a_collector,
    a_few,
    a_lake,
    as_before,
    injured,
    moved,
    on_s3,
    out_of_step,
    submission,
)
from tests.submissions_harness import NOON, Collector

STATE = ".listed.json"
A_RECORD = b"PAR1 a record PAR1"


def _no_record(lake: Path, _old: bytes) -> None:
    next((lake / "bronze" / "injuries").glob("*.parquet")).unlink()


def _no_bronze(lake: Path, _old: bytes) -> None:
    shutil.rmtree(lake / "bronze")


def _empty_bronze(lake: Path, _old: bytes) -> None:
    shutil.rmtree(lake / "bronze")
    (lake / "bronze" / "injuries").mkdir(parents=True)


def _no_state(lake: Path, _old: bytes) -> None:
    (lake / STATE).unlink()


def _torn_state(lake: Path, _old: bytes) -> None:
    (lake / STATE).write_bytes((lake / STATE).read_bytes()[:-20])


def _older_state(lake: Path, old: bytes) -> None:
    (lake / STATE).write_bytes(old)


def _empty(lake: Path, _old: bytes) -> None:
    shutil.rmtree(lake)


DAMAGE: dict[str, Callable[[Path, bytes], None]] = {
    "a record missing": _no_record,
    "no bronze folder": _no_bronze,
    "an empty bronze folder": _empty_bronze,
    "no state": _no_state,
    "a torn state": _torn_state,
    "an older state": _older_state,
    "no folder": _empty,
}


@pytest.mark.parametrize("rebuilt", [False, True], ids=["rows added", "table rebuilt"])
@pytest.mark.parametrize("damage", DAMAGE)
def test_a_damaged_copy_loses_no_record(tmp_path: Path, damage: str, rebuilt: bool) -> None:
    s3 = a_lake()
    collector = a_few(s3, tmp_path, ("Rossi",))
    lake = collector.lake
    old = (lake / STATE).read_bytes()
    for minute, name in ((5, "Neri"), (6, "Verdi")):
        collector.now = NOON + minute * MINUTE
        collector.run(submission(name, minute))
    before = on_s3(s3, BRONZE)
    DAMAGE[damage](lake, old)
    if rebuilt:
        out_of_step(s3)
    collector.now = NOON + 30 * MINUTE
    collector.run(submission("Gialli", 20))
    after = on_s3(s3, BRONZE)
    assert before.items() < after.items()
    assert len(after) == 4
    assert injured(s3, tmp_path / "s3") == ["Rossi", "Neri", "Verdi", "Gialli"]


@contextlib.contextmanager
def _refused(s3: Any, watched: Watched, said: str) -> Any:
    before = on_s3(s3)
    with pytest.raises(RecordsError, match=said):
        yield
    assert on_s3(s3) == before
    assert watched.writes == []


def test_a_record_changed_on_disk_stops_a_publish_before_its_first_write(tmp_path: Path) -> None:
    s3 = a_lake()
    collector = a_few(s3, tmp_path)
    record = next((collector.lake / "bronze" / "injuries").glob("*.parquet"))
    record.write_bytes(b"another record")
    watched = Watched(s3)
    copy = LakeCopy(watched, BUCKET, LAKE, collector.lake, bronze_listed=True)
    copy.refresh()
    (collector.lake / "silver" / "injuries" / "new.parquet").write_bytes(b"rows")
    with _refused(s3, watched, "1 record"):
        copy.publish(NOON)
    collector.run(submission("Gialli", 20))  # the next run starts from S3
    assert injured(s3, tmp_path / "s3") == ["Rossi", "Neri", "Verdi", "Gialli"]


@pytest.mark.parametrize("damage", ["missing", "changed", "no folder"])
def test_a_whole_copy_that_lost_records_refuses_too(tmp_path: Path, damage: str) -> None:
    """Every kind of copy checks: this one would have deleted them from S3."""
    s3 = a_lake()
    a_few(s3, tmp_path)
    watched = Watched(s3)
    copy = LakeCopy(watched, BUCKET, LAKE, tmp_path / "whole")
    copy.refresh()
    record = next((copy.local / "bronze" / "injuries").glob("*.parquet"))
    if damage == "missing":
        record.unlink()
    elif damage == "changed":
        record.write_bytes(b"another record")
    else:
        shutil.rmtree(copy.local / "bronze")
    with _refused(s3, watched, "record"):
        copy.publish(NOON, always_mark=True)


@pytest.mark.parametrize("lost", ["the table's description", "a month", "another file"])
def test_a_copy_that_lost_a_file_s3_needs_refuses(tmp_path: Path, lost: str) -> None:
    """A table this run doesn't touch: without the check, publishing would delete it from S3."""
    s3 = a_lake()
    collector = a_few(s3, tmp_path)
    collector.run({"facts": ["suspensions"]})
    table = collector.lake / "silver" / "suspensions"
    (month,) = table.glob("*.parquet")
    files = {
        "the table's description": table / "_table.json",
        "a month": month,
        "another file": collector.lake / "layout.json",
    }
    files[lost].unlink()
    watched = Watched(s3)
    collector.s3 = watched
    collector.now += MINUTE
    with _refused(s3, watched, files[lost].name):
        collector.run(submission("Gialli", 20))
    before = on_s3(s3)
    collector.now += MINUTE
    collector.run(submission("Gialli", 20))  # the next run starts from S3
    assert injured(s3, tmp_path / "s3") == ["Rossi", "Neri", "Verdi", "Gialli"]
    untouched = {key: tag for key, tag in before.items() if "/suspensions/" in key}
    assert len([key for key in untouched if "/silver/" in key]) == 2
    assert untouched.items() < on_s3(s3).items()


def _with_a_new_record(s3: Any, folder: Path) -> tuple[LakeCopy, Path]:
    copy = LakeCopy(s3, BUCKET, LAKE, folder, bronze_listed=True)
    copy.refresh()
    record = folder / "bronze" / "injuries" / "20261214T130000000000Z-0123456789ab.parquet"
    record.parent.mkdir(parents=True)
    record.write_bytes(A_RECORD)
    (folder / "silver" / "injuries" / "new.parquet").write_bytes(b"rows")
    return copy, record


def test_a_name_taken_on_s3_is_never_replaced(tmp_path: Path) -> None:
    """A record this copy never listed: S3 itself refuses, and no table is sent."""
    s3 = a_lake()
    a_few(s3, tmp_path)
    copy, record = _with_a_new_record(s3, tmp_path / "listed")
    s3.objects[f"{BRONZE}injuries/{record.name}"] = b"another record"
    before = on_s3(s3)
    with pytest.raises(RecordsError, match="taken"):
        copy.publish(NOON)
    assert on_s3(s3) == before
    again = LakeCopy(s3, BUCKET, LAKE, copy.local, bronze_listed=True)
    assert again.refresh() is True  # made again from S3: the same container isn't refused for ever
    assert again.publish(NOON) == 0


def test_a_record_cut_short_is_never_sent(tmp_path: Path) -> None:
    """Nothing could take it off S3 again, and every later rebuild would fail on it."""
    s3 = a_lake()
    a_few(s3, tmp_path)
    watched = Watched(s3)
    copy, record = _with_a_new_record(watched, tmp_path / "listed")
    record.write_bytes(A_RECORD[:-1])
    with _refused(s3, watched, "cut short"):
        copy.publish(NOON)


def test_a_record_already_sent_is_kept_and_the_rest_follows(tmp_path: Path) -> None:
    s3 = a_lake()
    a_few(s3, tmp_path)
    copy, record = _with_a_new_record(s3, tmp_path / "listed")
    s3.objects[f"{BRONZE}injuries/{record.name}"] = A_RECORD
    copy.publish(NOON)
    assert s3.objects[f"{LAKE}/silver/injuries/new.parquet"] == b"rows"


def test_a_publish_after_another_runs_refuses(tmp_path: Path) -> None:
    """Its tables could be older than the ones S3 has now."""
    s3 = a_lake()
    a_few(s3, tmp_path)
    watched = Watched(s3)
    copy, _ = _with_a_new_record(watched, tmp_path / "listed")
    moved(s3)
    with _refused(s3, watched, "another run"):
        copy.publish(NOON)


def _run(collector: Collector, event: dict[str, Any], *, before: bool) -> None:
    with as_before() if before else contextlib.nullcontext():
        collector.run(event)


@pytest.mark.parametrize("order", ["old new old new", "new old new old", "old old new new old"])
@pytest.mark.parametrize("rebuilt", [False, True], ids=["rows added", "tables rebuilt"])
def test_either_version_follows_the_other(tmp_path: Path, order: str, rebuilt: bool) -> None:
    """In the same container's disk and on the same S3, as after a deploy and after going back."""
    s3 = a_lake()
    collector = a_collector(s3, tmp_path)
    names = [f"Player {index}" for index in range(len(order.split()))]
    records: dict[str, str] = {}
    for minute, (version, name) in enumerate(zip(order.split(), names, strict=True)):
        collector.now = NOON + minute * MINUTE
        if rebuilt and minute:
            out_of_step(s3)
        _run(collector, submission(name, minute), before=version == "old")
        assert records.items() < on_s3(s3, BRONZE).items()
        records = on_s3(s3, BRONZE)
    assert injured(s3, tmp_path / "s3") == names


def test_the_former_copys_folder_is_left_alone(tmp_path: Path) -> None:
    s3 = a_lake()
    collector = a_collector(s3, tmp_path)
    with as_before():
        collector.run(submission("Rossi"))
    former = tmp_path / "collector-0"
    found = {path: path.read_bytes() for path in former.rglob("*") if path.is_file()}
    assert (former / ".copy.json") in found
    collector.now += MINUTE
    collector.run(submission("Neri", 1))
    assert {path: path.read_bytes() for path in former.rglob("*") if path.is_file()} == found
