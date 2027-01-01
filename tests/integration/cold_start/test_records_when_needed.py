"""mvp-cold-start AT-6 (R3.1, R3.3, R3.5; design C1, C2): a new collector container lists the lake's records
and fetches one only when it opens it, and the alerts still find news by the records' names."""

from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest

import fantadamus
from fantadamus.domains.availability.silver import INJURIES
from fantadamus.lake.duckdb_store import LakeStore
from fantadamus.lake.s3_lake import LakeCopy
from tests.aws_harness import BUCKET
from tests.cold_start_harness import (
    BRONZE,
    LAKE,
    MINUTE,
    Watched,
    a_collector,
    a_few,
    a_lake,
    injured,
    on_s3,
    submission,
)
from tests.submissions_harness import NOON

SOURCE = Path(fantadamus.__file__).parent


def test_at6_a_cold_run_with_nothing_to_store_fetches_no_record(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    s3 = a_lake()
    a_few(s3, tmp_path)
    before, watched = on_s3(s3), Watched(s3)
    cold = a_collector(watched, tmp_path / "cold")
    cold.env |= {"FANTADAMUS_READ_FROM_AWS": "", "FANTADAMUS_ALERTS_TOPIC": "topic"}
    for minutes, news in ((10, True), (50, False)):  # the alerts look back half an hour
        cold.now, cold.container = NOON + minutes * MINUTE, cold.container + 1
        capsys.readouterr()
        ran = cold.run({"due": True}, object())
        assert ran["published"] == 0
        assert (json.dumps({"alerts": {}}) in capsys.readouterr().out) is news
    assert watched.records() == []
    assert on_s3(s3) == before


def test_a_repeated_submission_fetches_only_its_own_record(tmp_path: Path) -> None:
    s3 = a_lake()
    a_few(s3, tmp_path)
    records = on_s3(s3, BRONZE)
    watched = Watched(s3)
    cold = a_collector(watched, tmp_path / "cold")
    cold.now = NOON + 30 * MINUTE
    answered = cold.run(submission("Neri", 1))
    assert watched.records() == [f"{BRONZE}injuries/{answered['receipt']['bronze_id']}.parquet"]
    assert on_s3(s3, BRONZE) == records
    assert injured(s3, tmp_path / "s3") == ["Rossi", "Neri", "Verdi"]


def test_a_new_submission_fetches_none(tmp_path: Path) -> None:
    s3 = a_lake()
    a_few(s3, tmp_path)
    watched = Watched(s3)
    cold = a_collector(watched, tmp_path / "cold")
    cold.now = NOON + 30 * MINUTE
    assert cold.run(submission("Gialli", 20))["receipt"]["rows"] == 1
    assert watched.records() == []
    assert len(on_s3(s3, BRONZE)) == 4
    assert injured(s3, tmp_path / "s3") == ["Rossi", "Neri", "Verdi", "Gialli"]


def test_a_cold_run_asks_for_no_more_objects_as_records_grow(tmp_path: Path) -> None:
    s3 = a_lake()
    a_few(s3, tmp_path)
    asked: list[int] = []
    for size in (0, 200):
        for index in range(size):
            s3.objects[f"{BRONZE}fixtures/2026{index:04}-0123456789ab.parquet"] = b"a record"
        watched = Watched(s3)
        cold = a_collector(watched, tmp_path / f"cold-{size}")
        cold.env["FANTADAMUS_READ_FROM_AWS"] = ""
        cold.run({"due": True})
        asked.append(len([key for key in watched.gets if key.startswith(f"{LAKE}/")]))
        assert watched.lists.count(f"{LAKE}/") == 1
    assert asked[0] == asked[1]


def test_a_record_is_listed_before_it_is_opened(tmp_path: Path) -> None:
    """A store whose records are elsewhere: their names are known without opening them."""

    class Elsewhere:
        def __init__(self) -> None:
            self.asked: list[tuple[str, str]] = []

        def listed(self, source: str) -> list[str]:
            return ["20261214T115500000000Z-0123456789ab"]

        def fetch(self, source: str, part: str = "") -> None:
            self.asked.append((source, part))

    elsewhere = Elsewhere()
    store = LakeStore(tmp_path, records=elsewhere)
    assert store.received(INJURIES.source, NOON - 10 * MINUTE, NOON) == elsewhere.listed("injuries")
    assert elsewhere.asked == []
    store.bronze_files(INJURIES.source)
    store.bronze_with(INJURIES.source, "abcdef0123456789")
    assert elsewhere.asked == [("injuries", ""), ("injuries", "-abcdef012345")]


def test_a_new_record_never_takes_a_listed_name(tmp_path: Path) -> None:
    """The same facts received in the same microsecond as a record this container never opened."""
    s3 = a_lake()
    a_few(s3, tmp_path, ("Rossi",))
    (record,) = on_s3(s3, BRONZE)
    copy = LakeCopy(s3, BUCKET, LAKE, tmp_path / "listed", bronze_listed=True)
    copy.refresh()
    (found,) = LakeStore(tmp_path / "collector-0-listed").read_bronze(INJURIES.source)
    taken = LakeStore(copy.local, records=copy).append_bronze(found.envelope)
    assert taken == f"{Path(record).stem}-1"


def test_no_other_module_opens_the_records() -> None:
    """A path into `bronze/` built anywhere else could find an empty folder and say nothing."""
    allowed = {"lake/duckdb_store.py", "lake/s3_lake.py", "lake/migrate.py"}
    found: set[str] = set()
    for path in SOURCE.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        docs = {
            node.value
            for node in ast.walk(tree)
            if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)
        }
        for node in ast.walk(tree):
            said = node.value if isinstance(node, ast.Constant) and node not in docs else None
            if isinstance(said, str) and (said == "bronze" or "bronze/" in said):
                found.add(path.relative_to(SOURCE).as_posix())
    assert found <= allowed
    assert "lake/duckdb_store.py" in found
