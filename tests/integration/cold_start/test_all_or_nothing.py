"""mvp-cold-start R3.2 (design C2): a table written again has the rows of every record S3 lists, or the run
fails with S3 as it was, and the next run puts it right."""

from __future__ import annotations

import datetime as dt
import itertools
from pathlib import Path
from typing import Any

import pytest
from botocore.exceptions import ClientError

from fantadamus.advice.calibrate import Calibrator
from fantadamus.advice.submissions import Submitted, store_submitted
from fantadamus.contracts.envelope import BronzeEnvelope
from fantadamus.domains.availability.silver import INJURIES
from fantadamus.domains.facts import payload_hash, read_silver, rebuild
from fantadamus.lake.duckdb_store import LakeStore
from fantadamus.lake.s3_lake import LakeCopy, RecordsError
from tests.aws_harness import BUCKET
from tests.cold_start_harness import (
    BRONZE,
    CLUBS,
    LAKE,
    MINUTE,
    Watched,
    a_collector,
    a_few,
    a_lake,
    injured,
    on_s3,
    out_of_step,
    submission,
)
from tests.submissions_harness import NOON, injury

EVENTS: dict[str, dict[str, Any]] = {
    "a submission": submission("Gialli", 20),
    "a page": {"facts": ["injuries"]},
}
STORED = {"a submission": "Gialli", "a page": "Bianchi"}


@pytest.mark.parametrize("event", EVENTS)
def test_a_table_out_of_step_is_written_from_every_record(tmp_path: Path, event: str) -> None:
    s3 = a_lake()
    a_few(s3, tmp_path)
    out_of_step(s3)
    watched = Watched(s3)
    cold = a_collector(watched, tmp_path / "cold")
    cold.now = NOON + 30 * MINUTE
    cold.run(EVENTS[event])
    assert len(watched.records()) == 3
    assert injured(s3, tmp_path / "s3") == ["Rossi", "Neri", "Verdi", STORED[event]]


@pytest.mark.parametrize("code", ["AccessDenied", "SlowDown", "NoSuchKey", "PreconditionFailed"])
@pytest.mark.parametrize("event", EVENTS)
@pytest.mark.parametrize("next_run", ["the same container", "a new container"])
def test_one_record_that_cannot_be_fetched_stops_the_run(
    tmp_path: Path, event: str, code: str, next_run: str
) -> None:
    """Also one listed a moment ago and gone (`NoSuchKey`)."""
    s3 = a_lake()
    a_few(s3, tmp_path, ("Rossi", "Neri", "Verdi", "Blu", "Viola"))
    out_of_step(s3)
    before, records = on_s3(s3), on_s3(s3, BRONZE)
    middle = sorted(records)[2]
    watched = Watched(s3, fails=lambda key: code if key == middle else None)
    cold = a_collector(watched, tmp_path / "cold")
    cold.now = NOON + 30 * MINUTE
    with pytest.raises((RecordsError, ClientError)):
        cold.run(EVENTS[event])
    assert on_s3(s3) == before
    assert not [key for key in watched.writes if key.startswith(f"{LAKE}/")]
    watched.fails = lambda _key: None
    cold.now += 15 * MINUTE
    cold.container += next_run == "a new container"
    cold.run(EVENTS[event])
    # The same container still has the page it read in the run that failed, and keeps it beside the new read.
    reads = 2 if (event, next_run) == ("a page", "the same container") else 1
    stored = [STORED[event]] * reads
    assert injured(s3, tmp_path / "s3") == ["Rossi", "Neri", "Verdi", "Blu", "Viola", *stored]
    assert on_s3(s3, BRONZE).items() > records.items()


def test_a_page_whose_store_failed_is_still_due(tmp_path: Path) -> None:
    """A page counts as read once its run has stored it: the next scheduled run reads it again."""
    s3 = a_lake()
    a_few(s3, tmp_path)
    out_of_step(s3)
    watched = Watched(s3, fails=lambda key: "SlowDown" if key.startswith(f"{BRONZE}injuries/") else None)
    cold = a_collector(watched, tmp_path / "cold")
    cold.now = NOON + dt.timedelta(days=2)
    before = on_s3(s3, "home/")
    with pytest.raises(ClientError):
        cold.run({"due": True})
    assert {key for key in on_s3(s3, "home/").keys() - before.keys() if "robots" not in key} == set()
    watched.fails, cold.container = lambda _key: None, 1
    cold.now += 15 * MINUTE
    assert "injuries" in cold.run({"due": True})["due"]
    assert injured(s3, tmp_path / "s3") == ["Rossi", "Neri", "Verdi", "Bianchi"]


STOPS = {
    "a record can't be fetched": None,
    "after the first month's file": "_write_month",
    "before the table takes effect": "_describe",
    "before the old files are removed": "_tidy",
}


@pytest.mark.parametrize("stop", STOPS)
def test_a_scoring_that_stops_during_a_rebuild_publishes_no_half_written_table(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], stop: str
) -> None:
    """Scoring stores pages too, and an error there doesn't end the run (mvp-online R5.5): the record it added
    goes to S3, and the table is the one before or the whole new one, for the endpoint too. The next store
    writes it from every record and leaves no other file."""
    s3 = a_lake()
    cold = a_few(s3, tmp_path)
    cold.now = NOON + dt.timedelta(days=30)  # a second month's file
    cold.run(submission("Blu", 30 * 24 * 60 - 5))
    rows = injured(s3, tmp_path / "before")
    out_of_step(s3)
    before, method = on_s3(s3), STOPS[stop]
    middle = sorted(on_s3(s3, f"{BRONZE}injuries/"))[1]
    watched = Watched(s3, fails=lambda key: "SlowDown" if method is None and key == middle else None)
    cold = a_collector(watched, tmp_path / "cold")
    cold.env["FANTADAMUS_READ_FROM_AWS"] = ""
    cold.now = NOON + dt.timedelta(days=30, minutes=30)

    def scoring(self: Calibrator, at: dt.datetime) -> None:
        submitted = Submitted.model_validate(submission("Gialli", 30 * 24 * 60 + 20)["submit"])
        store_submitted(
            self.lake, submitted, allowed_hosts=("fantacalcio.it",), clock=lambda: at, clubs=CLUBS
        )

    with monkeypatch.context() as scored:
        scored.setattr(Calibrator, "if_due", scoring)
        if method is not None:
            real, calls = getattr(LakeStore, method), itertools.count(1)

            def stopping(*args: Any, **kwargs: Any) -> Any:
                if next(calls) > (method == "_write_month"):
                    raise OSError("stopped on purpose")
                return real(*args, **kwargs)

            scored.setattr(LakeStore, method, stopping)
        ran = cold.run({"due": True})
    assert ran["scored"] is None
    assert ran["published"] > 0
    assert "scoring failed" in capsys.readouterr().out
    assert on_s3(s3, BRONZE).items() > {key: tag for key, tag in before.items() if BRONZE in key}.items()
    found = [*rows, "Gialli"] if method == "_tidy" else rows
    assert injured(s3, tmp_path / "s3") == found
    endpoint = LakeCopy(s3, BUCKET, LAKE, tmp_path / "endpoint", silver_only=True)
    endpoint.refresh()
    answers = LakeStore(endpoint.local, silver_only=True)
    assert [row.name for row in read_silver(answers, INJURIES)] == found
    cold = a_collector(s3, tmp_path / "next")
    cold.now = NOON + dt.timedelta(days=30, minutes=45)
    cold.run(submission("Viola", 30 * 24 * 60 + 40))
    assert injured(s3, tmp_path / "later") == [*rows, "Gialli", "Viola"]
    table = [key for key in on_s3(s3) if f"/silver/{INJURIES.table.name}/" in key]
    assert len(table) == 3  # its description and a file for each month


def test_a_record_gone_since_it_was_listed_stops_a_rebuild(tmp_path: Path) -> None:
    """Bronze only grows, so a shorter list is never a reason to write a shorter table."""
    s3 = a_lake()
    a_few(s3, tmp_path)
    copy = LakeCopy(s3, BUCKET, LAKE, tmp_path / "listed", bronze_listed=True)
    copy.refresh()
    lake = LakeStore(copy.local, records=copy)
    rows = lake.read_rows(INJURIES.table)
    del s3.objects[sorted(on_s3(s3, BRONZE))[1]]
    with pytest.raises(RecordsError, match="1 record"):
        rebuild(lake, INJURIES, CLUBS)
    assert lake.read_rows(INJURIES.table) == rows


def test_a_record_that_arrives_damaged_stops_a_rebuild(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    s3 = a_lake()
    a_few(s3, tmp_path)
    copy = LakeCopy(s3, BUCKET, LAKE, tmp_path / "listed", bronze_listed=True)
    copy.refresh()
    one = sorted(on_s3(s3, BRONZE))[1]
    whole, real = s3.objects[one], s3.get_object

    def cut(**asked: Any) -> dict[str, Any]:
        found = real(**asked)
        if asked["Key"] == one:
            found["Body"] = type(found["Body"])(whole[:-1])
        return found

    monkeypatch.setattr(s3, "get_object", cut)
    with pytest.raises(RecordsError, match="1 record"):
        rebuild(LakeStore(copy.local, records=copy), INJURIES, CLUBS)


def test_a_rebuild_has_the_records_another_container_added_since(tmp_path: Path) -> None:
    """A publish that stopped after the record leaves the marker where it was: a list kept since then lacks
    it, and a rebuild asks again."""
    s3 = a_lake()
    collector = a_few(s3, tmp_path)
    copy = LakeCopy(s3, BUCKET, LAKE, tmp_path / "listed", bronze_listed=True)
    copy.refresh()
    marker = s3.objects[f"{LAKE}/_written.json"]
    collector.run(submission("Gialli", 20))
    s3.objects[f"{LAKE}/_written.json"] = marker
    assert copy.refresh() is False
    lake = LakeStore(copy.local, records=copy)
    assert rebuild(lake, INJURIES, CLUBS) == 4


def test_a_list_of_more_than_a_thousand_records_is_read_whole(tmp_path: Path) -> None:
    """S3 answers 1,000 at a time."""
    size, s3 = 1_050, a_lake()
    mac = LakeStore(tmp_path / "mac")
    for index in range(size):
        mac.append_bronze(_envelope(f"Player {index}", NOON + dt.timedelta(seconds=index)))
    for path in mac.bronze_files(INJURIES.source):
        s3.objects[f"{BRONZE}injuries/{path.name}"] = path.read_bytes()
    assert len(list(s3.paginate(Prefix=BRONZE))) == 2
    cold = a_collector(s3, tmp_path / "cold")
    cold.now = NOON + dt.timedelta(hours=2)
    out_of_step(s3)
    cold.run(submission("Gialli", 100))
    assert len(on_s3(s3, BRONZE)) == size + 1
    assert injured(s3, tmp_path / "s3") == [*(f"Player {index}" for index in range(size)), "Gialli"]


def _envelope(name: str, at: dt.datetime) -> BronzeEnvelope:
    given = injury(name, at)
    payload = INJURIES.contract.model_validate(given["payload"])
    return BronzeEnvelope(
        source=INJURIES.source,
        source_url=given["source_url"],
        published_at=None,
        captured_at=at,
        received_at=at,
        content_sha256=payload_hash(payload),
        contract_version=payload.__version__,
        submitted_by="owner",
        payload=payload.model_dump(mode="json"),
    )
