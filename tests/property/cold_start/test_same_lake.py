"""mvp-cold-start AT-5 (R3.2 to R3.4; design P1, P2): the collector that fetches records when it needs them
leaves the lake that the one copying everything leaves, and damage to its copy's files never costs a record or
a row."""

from __future__ import annotations

import contextlib
import datetime as dt
import itertools
import tempfile
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any
from unittest import mock

from botocore.exceptions import ClientError
from hypothesis import given
from hypothesis import strategies as st

from fantadamus.domains.availability.silver import INJURIES, SUSPENSIONS
from fantadamus.domains.facts import rebuild
from fantadamus.lake.duckdb_store import LakeStore
from fantadamus.lake.s3_lake import RecordsError
from tests.cold_start_harness import BRONZE, CLUBS, LAKE, a_collector, a_lake, as_before, on_s3, out_of_step
from tests.hypothesis_profiles import disk_bound
from tests.memory_s3 import MemoryS3
from tests.submissions_harness import NOON, Collector, client_error, injury, published

TABLES = (INJURIES, SUSPENSIONS)
NAMES = ("Rossi", "Neri", "Verdi")
SUBMIT = st.tuples(st.just("submit"), st.sampled_from(NAMES), st.integers(0, 2))
PAGE = st.tuples(st.just("page"), st.sampled_from(["injuries", "suspensions"]), st.just(0))
NEW_CONTAINER = st.tuples(st.just("container"), st.just(""), st.just(0))
OUT_OF_STEP = st.tuples(st.just("out of step"), st.just(""), st.just(0))
STEPS = st.lists(
    st.one_of(
        SUBMIT,
        PAGE,
        NEW_CONTAINER,
        OUT_OF_STEP,
        st.tuples(st.just("submit, publish stops"), st.sampled_from(NAMES), st.integers(0, 4)),
        st.tuples(st.just("page, publish stops"), st.just("injuries"), st.integers(0, 6)),
        st.tuples(st.just("submit, store stops"), st.sampled_from(NAMES), st.integers(0, 2)),
        st.tuples(st.just("days pass"), st.just(""), st.integers(1, 20)),
    ),
    min_size=1,
    max_size=9,
)


class StoppedError(Exception):
    """A store stopped on purpose, just before it took effect."""


def _stops(*_args: Any) -> None:
    raise StoppedError


@contextlib.contextmanager
def _stopping(s3: MemoryS3, step: str, sends: int) -> Iterator[None]:
    """The run's store stops before its table takes effect, or its publish after `sends` files that S3 didn't
    have: only the former collector sends a record again that an earlier publish left there."""
    if step.endswith("store stops"):
        with mock.patch.object(LakeStore, "_describe", _stops):
            yield
    elif step.endswith("publish stops"):
        sent, real = itertools.count(1), s3.put_object

        def put(**asked: Any) -> dict[str, Any]:
            if s3.objects.get(asked["Key"]) != asked["Body"] and next(sent) > sends:
                raise client_error("SlowDown", "PutObject")
            return real(**asked)

        with mock.patch.object(s3, "put_object", put):
            yield
    else:
        yield


def _event(step: str, what: str, number: int, now: dt.datetime) -> dict[str, Any]:
    if step.startswith("page"):
        return {"facts": [what]}
    read = now - dt.timedelta(days=number)  # by a new month, one read in the last
    given_ = injury(what, read.replace(hour=9, minute=0)) | {"published_at": None}
    return {"submit": {"tool": "submit_injuries", "submitted_by": "friend", **given_}}


def _took(collector: Collector, step: str, what: str, number: int) -> Any:
    """One step for a collector: what it answered, or how it failed."""
    if step == "container":
        collector.container += 1
    elif step == "an older container":
        collector.container = 0
    elif step == "out of step":
        out_of_step(collector.s3)
    elif step != "days pass":
        collector.injured = f"Bianchi {collector.now:%d %H%M}"
        try:
            with _stopping(collector.s3, step, number):
                answered = collector.run(_event(step, what, number, collector.now))
        except (ClientError, StoppedError) as error:
            return type(error).__name__
        return answered.get("receipt") or [page["outcome"] for page in answered["pages"]]
    return None


def _tables(lake: Path) -> dict[str, Any]:
    """Each table: what it says of itself but its files' names, and its rows in their order."""
    store = LakeStore(lake)
    found: dict[str, Any] = {}
    for domain in TABLES:
        written = store.description(domain.table)
        said = written.model_dump(exclude={"files"}) if written is not None else None
        found[domain.table.name] = (said, store.months(domain.table), store.read_rows(domain.table))
    return found


def _records(s3: MemoryS3) -> dict[str, bytes]:
    return {key: data for key, data in s3.objects.items() if key.startswith(BRONZE)}


@disk_bound
@given(steps=STEPS)
def test_at5_the_same_lake_as_a_collector_that_copies_everything(steps: list[tuple[str, str, int]]) -> None:
    with tempfile.TemporaryDirectory() as made:
        folder = Path(made)
        former, new = (a_collector(a_lake(), folder / name) for name in ("former", "new"))
        for step, what, number in steps:
            later = dt.timedelta(days=number) if step == "days pass" else dt.timedelta(minutes=15)
            for collector in (former, new):
                collector.now += later
            with as_before():
                expected = _took(former, step, what, number)
            assert _took(new, step, what, number) == expected
        assert _records(new.s3) == _records(former.s3)
        ours, theirs = (
            published(each.s3, folder / f"s3-{index}") for index, each in enumerate((new, former))
        )
        assert _tables(ours) == _tables(theirs)


def _files(lake: Path, s3: MemoryS3) -> list[Path]:
    """The copy's files but a record no publish had sent, whose run was reported as failed: S3 has nothing to
    lose there, and the collector before this one did no better (design, "When a run fails")."""
    found = sorted(path for path in lake.rglob("*") if path.is_file()) if lake.is_dir() else []
    records = {
        path: f"{LAKE}/{path.relative_to(lake).as_posix()}" for path in found if path.match("bronze/*/*")
    }
    return [path for path in found if path not in records or records[path] in s3.objects]


def _deleted(files: list[Path], index: int) -> None:
    if files:
        files[index % len(files)].unlink()


def _cut(files: list[Path], index: int) -> None:
    """A record or the state file, its end missing."""
    found = [path for path in files if path.match("bronze/*/*") or path.name == ".listed.json"]
    if found:
        path = found[index % len(found)]
        path.write_bytes(path.read_bytes()[:-9])


DAMAGE: dict[str, Callable[[list[Path], int], None]] = {"a file deleted": _deleted, "a file cut": _cut}
DAMAGED = st.lists(
    st.one_of(
        SUBMIT,
        PAGE,
        NEW_CONTAINER,
        OUT_OF_STEP,
        st.tuples(st.just("submit, publish stops"), st.sampled_from(NAMES), st.integers(0, 4)),
        st.tuples(st.just("an older container"), st.just(""), st.just(0)),
        st.tuples(st.sampled_from(sorted(DAMAGE)), st.just(""), st.integers(0, 40)),
    ),
    min_size=1,
    max_size=7,
)


def _stored(collector: Collector, answered: Any, added: set[str]) -> set[str]:
    """The IDs of the records that a step reported stored: the receipt's, or those a page's read added."""
    if isinstance(answered, dict):
        return {answered["bronze_id"]}
    now = f"{collector.now:%Y%m%dT%H%M%S}"  # not one that an earlier publish left unsent
    return (
        {Path(key).stem for key in added if Path(key).name.startswith(now)}
        if answered == ["stored"]
        else set()
    )


@disk_bound
@given(steps=DAMAGED)
def test_p2_damage_to_the_copy_costs_no_record_and_no_row(steps: list[tuple[str, str, int]]) -> None:
    """The record of a run that failed may be on S3 without its rows, until the fact is sent or read again, as
    with a copy of every record: every fact reported stored has its rows, and no others are there."""
    with tempfile.TemporaryDirectory() as made:
        folder, stored = Path(made), set[str]()
        collector = a_collector(a_lake(), folder)
        collector.now, s3 = NOON, collector.s3
        for step, what, number in [*steps, ("submit", "Gialli", 0), ("submit", "Viola", 0)]:
            collector.now += dt.timedelta(minutes=15)
            if step in DAMAGE:
                DAMAGE[step](_files(collector.lake, s3), number)
                continue
            lake, records = on_s3(s3), on_s3(s3, BRONZE)
            try:
                answered = _took(collector, step, what, number)
            except RecordsError:
                refused = on_s3(s3)  # added records at most, and the next run starts again
                assert lake.items() <= refused.items()
                assert all(key.startswith(BRONZE) for key in refused.keys() - lake.keys())
                answered = _took(collector, step, what, number)
            after = on_s3(s3, BRONZE)
            assert records.items() <= after.items()
            stored |= _stored(collector, answered, after.keys() - records.keys())
        store = LakeStore(published(s3, folder / "s3"))
        for domain in TABLES:
            found = store.read_rows(domain.table)
            rebuild(store, domain, CLUBS)
            whole = store.read_rows(domain.table)
            if not any(step.endswith("stops") for step, _, _ in steps):
                assert found == whole
            rest = iter(whole)
            assert all(row in rest for row in found)  # some of a rebuild's rows, in its order
            envelopes = [
                each.envelope for each in store.read_bronze(domain.source) if each.bronze_id in stored
            ]
            reported = {(each.content_sha256, each.captured_at) for each in envelopes}
            assert reported <= {(row["content_sha256"], row["captured_at"]) for row in found}
