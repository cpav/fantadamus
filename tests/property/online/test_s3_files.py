"""mvp-online P1 (R3.1, R3.2): two writers of one file on S3 never lose a change silently. Each append and
update is kept; a write lands only when its writer saw the latest version, and otherwise raises
`ConflictError` and leaves the file as it was."""

from __future__ import annotations

import itertools
from collections.abc import Iterator
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from fantadamus.lake.files import ConflictError, update
from fantadamus.lake.s3_files import S3Files
from tests.aws_harness import BUCKET, aws
from tests.hypothesis_profiles import disk_bound

UNSEEN = object()
FOLDERS = itertools.count()
OPS = st.lists(
    st.tuples(
        st.sampled_from(["append", "update", "read", "write"]), st.integers(0, 1), st.sampled_from("abc")
    ),
    max_size=10,
)


@pytest.fixture(scope="module")
def client() -> Iterator[Any]:
    """One `moto` S3 for every example: starting it is most of an example's time, and 500 of them overran the
    thorough run's two minutes (2026-12-16). Each example gets a folder of its own instead."""
    with aws() as made:
        yield made


@disk_bound  # moto keeps object bodies in temporary files
@given(ops=OPS)
def test_p1_no_change_is_lost_silently(client: Any, ops: list[tuple[str, int, str]]) -> None:
    folder = f"home/league-{next(FOLDERS)}"
    writers = [S3Files(client, BUCKET, folder), S3Files(client, BUCKET, folder)]
    truth: str | None = None
    seen: list[object] = [UNSEEN, UNSEEN]
    for op, who, text in ops:
        files = writers[who]
        if op == "append":
            files.append("owner.json", text)
            truth = (truth or "") + text + "\n"
            seen[who] = truth
        elif op == "update":

            def add(old: str | None, line: str = text) -> str:
                return (old or "") + line.upper() + "\n"

            truth = update(files, "owner.json", add)
            seen[who] = truth
        elif op == "read":
            assert files.read("owner.json") == truth
            seen[who] = truth
        elif seen[who] is UNSEEN or seen[who] == truth:
            files.write("owner.json", text)
            truth = text
            seen[who] = truth
        else:
            try:
                files.write("owner.json", text)
            except ConflictError:
                seen[who] = UNSEEN
            else:
                raise AssertionError("a stale write landed")
    assert S3Files(client, BUCKET, folder).read("owner.json") == truth
