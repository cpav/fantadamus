"""mvp-submissions R1.3, R2.3 (design C3): the collector stores a submission once, whatever happened to the
first try, and logs it without a name."""

from __future__ import annotations

import datetime as dt
import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from fantadamus.lake.s3_lake import MARKER, LakeCopy
from tests.aws_harness import BUCKET
from tests.integration.online.test_collector import a_home
from tests.submissions_harness import NOON, ONLINE, Collector, injury, names, published, records

MINUTE = dt.timedelta(minutes=1)


def _event(**changed: Any) -> dict[str, Any]:
    given = injury(**changed) | {"published_at": None}
    return {"submit": {"tool": "submit_injuries", "submitted_by": "friend", **given}}


def test_the_same_submission_is_stored_once(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    with a_home(tmp_path) as (s3, env):
        collector = Collector(s3, env | ONLINE, tmp_path)
        first = collector.run(_event())
        collector.now += MINUTE
        collector.container += 1  # another container, knowing only what S3 holds
        assert collector.run(_event()) == first
        assert first["receipt"]["rows"] == 1
        read_later = collector.run(_event(at=NOON + MINUTE))  # the same facts read again are a new read
        assert read_later["receipt"] != first["receipt"]
        assert len(records(published(s3, tmp_path / "s3"))) == 2
    logged = capsys.readouterr().out.splitlines()
    assert [json.loads(line) for line in logged] == [{"submitted": "submit_injuries", "rows": 1}] * 3


def test_a_submission_found_without_its_rows_gets_them(tmp_path: Path) -> None:
    """A publish that stopped after the bronze record, in a container that then ended."""
    with a_home(tmp_path) as (s3, env):
        collector = Collector(s3, env | ONLINE, tmp_path)
        collector.run(_event(name="Neri", at=NOON - MINUTE))
        before = published(s3, tmp_path / "before")
        collector.run(_event())
        for item in s3.list_objects_v2(Bucket=BUCKET, Prefix="home/lake/silver/")["Contents"]:
            s3.delete_object(Bucket=BUCKET, Key=item["Key"])
        for path in (before / "silver").rglob("*.*"):
            s3.put_object(
                Bucket=BUCKET,
                Key=f"home/lake/{path.relative_to(before).as_posix()}",
                Body=path.read_bytes(),
            )
        collector.container += 1
        assert collector.run(_event())["receipt"]["rows"] == 1
        lake = published(s3, tmp_path / "s3")
        assert names(lake) == ["Neri", "Rossi"]
        assert len(records(lake)) == 2


def test_a_submission_found_without_the_marker_moves_it(tmp_path: Path) -> None:
    """A publish that stopped after the last file and before the marker, in a container that then ended: the
    retry has nothing to send, and the endpoints' copies still need to hear of it."""
    with a_home(tmp_path) as (s3, env):
        collector = Collector(s3, env | ONLINE, tmp_path)
        collector.run(_event(name="Neri", at=NOON - MINUTE))
        endpoint = LakeCopy(s3, BUCKET, "home/lake", tmp_path / "endpoint")
        endpoint.refresh()
        marker = s3.get_object(Bucket=BUCKET, Key=f"home/lake/{MARKER}")["Body"].read()
        collector.run(_event())
        s3.put_object(Bucket=BUCKET, Key=f"home/lake/{MARKER}", Body=marker)
        collector.container += 1
        assert collector.run(_event())["receipt"]["rows"] == 1
        endpoint.refresh()
        assert names(endpoint.local) == ["Neri", "Rossi"]


def test_a_refused_submission_gives_its_reason(tmp_path: Path) -> None:
    with a_home(tmp_path) as (s3, env):
        collector = Collector(s3, env | ONLINE, tmp_path)
        refused = collector.run(_event(club="Atlantide"))
        assert refused["receipt"] is None
        assert refused["refused"].startswith("unknown club 'Atlantide'")
        broken = _event()
        broken["submit"]["payload"] = {"clubs": []}
        assert collector.run(broken)["receipt"] is None
        shutil.rmtree(tmp_path / "collector-0")
        assert records(published(s3, tmp_path / "s3")) == []
