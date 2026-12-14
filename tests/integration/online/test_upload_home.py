"""mvp-online R3.5 (design C3): the owner's home goes to S3 once, every file's bytes kept, the copy of the
lake from before `mvp-app` left behind, and the lake's marker set so that a reader copies it."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest
from scripts.tools import upload_home

from fantadamus.lake.s3_lake import MARKER
from tests.aws_harness import BUCKET, aws

AT = dt.datetime(2026, 12, 14, 12, tzinfo=dt.UTC)
HOME = {
    "lake/layout.json": b'{"version": 2}\n',
    "lake/bronze/fixtures/a.parquet": b"PAR1 fixtures",
    "lake/silver/fixtures/_table.json": b"{}",
    "league/owner-squads.json": b'{"teams": {}}\n',
    "decisions/2026-12.jsonl": b'{"a": 1}\n',
    "collect/robots/example.org.txt": b"User-agent: *\n",
}
LEFT = {"lake.before-mvp-app/layout.json": b"old", "league/.DS_Store": b"mac"}


def _home(root: Path) -> Path:
    for name, data in {**HOME, **LEFT}.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_bytes(data)
    return root


def test_every_file_goes_up_byte_for_byte(tmp_path: Path) -> None:
    with aws() as client:
        counts = upload_home.upload(_home(tmp_path), client, BUCKET, "home", AT)
        assert counts == upload_home.Counts(files=6, left=2, checked=6)
        for name, data in HOME.items():
            assert client.get_object(Bucket=BUCKET, Key=f"home/{name}")["Body"].read() == data
        assert b'"written": 1' in client.get_object(Bucket=BUCKET, Key=f"home/lake/{MARKER}")["Body"].read()


def test_a_home_already_there_is_never_overwritten(tmp_path: Path) -> None:
    with aws() as client:
        upload_home.upload(_home(tmp_path), client, BUCKET, "home", AT)
        with pytest.raises(upload_home.NotEmptyError, match="home/ already holds"):
            upload_home.upload(tmp_path, client, BUCKET, "home", AT)


def test_counts_only_are_reported(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    with aws() as client:
        upload_home.report(upload_home.upload(_home(tmp_path), client, BUCKET, "home", AT))
    said = capsys.readouterr().out
    assert (
        said == "6 files uploaded and checked; 2 left behind (the lake from before mvp-app, hidden files)\n"
    )
