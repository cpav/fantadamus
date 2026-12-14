"""mvp-online P4 (R3.3): whatever the lake on S3 holds, the endpoint's copy after a refresh has the same
files, byte for byte; and with the marker unmoved, a refresh copies nothing."""

from __future__ import annotations

import datetime as dt
import tempfile
from pathlib import Path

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


def _tree(root: Path) -> dict[str, bytes]:
    files = (path for path in root.rglob("*") if path.is_file() and not path.name.startswith("."))
    return {path.relative_to(root).as_posix(): path.read_bytes() for path in files}


@disk_bound
@given(first=LAKES, second=LAKES)
def test_p4_the_copy_is_the_lake(first: dict[str, bytes], second: dict[str, bytes]) -> None:
    with aws() as client, tempfile.TemporaryDirectory() as folder:
        writer = LakeCopy(client, BUCKET, "home/lake", Path(folder) / "writer")
        reader = LakeCopy(client, BUCKET, "home/lake", Path(folder) / "reader")
        for lake in (first, second):
            for name in _tree(writer.local):
                (writer.local / name).unlink()
            for name, data in lake.items():
                (writer.local / name).parent.mkdir(parents=True, exist_ok=True)
                (writer.local / name).write_bytes(data)
            writer.publish(AT)
            reader.refresh()
            assert _tree(reader.local) == lake
            assert reader.refresh() is False  # the marker hasn't moved
