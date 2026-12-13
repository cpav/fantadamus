"""mvp-gate P2 (R3.4): what the property layer's guard stops, for any audited operation (design C3). The guard
inside a test run is checked in `tests/integration/gate/test_guard.py`."""

from __future__ import annotations

import os

from hypothesis import given
from hypothesis import strategies as st

from tests.disk_guard import CHANGES, LET_THROUGH, PROCESSES, blocked

folders = st.lists(st.sampled_from(["tmp", "lake", "data", "x y", *LET_THROUGH]), min_size=1, max_size=4)
paths = folders.map(lambda parts: "/" + "/".join([*parts, "file.json"]))
read_modes = st.sampled_from(["r", "rb", "rt"])
write_modes = st.sampled_from(["w", "wb", "a", "ab", "x", "r+", "rb+", "w+"])


def _let_through(path: str) -> bool:
    return any(folder in path.split("/") for folder in LET_THROUGH)


@given(paths, read_modes)
def test_p2_reading_is_never_stopped(path: str, mode: str) -> None:
    assert blocked("open", (path, mode, os.O_RDONLY)) is None
    assert blocked("open", (path, None, os.O_RDONLY)) is None


@given(paths, write_modes)
def test_p2_writing_is_stopped_outside_the_let_through_folders(path: str, mode: str) -> None:
    assert (blocked("open", (path, mode, 0)) is None) == _let_through(path)
    assert (blocked("open", (path, None, os.O_WRONLY | os.O_CREAT)) is None) == _let_through(path)


@given(paths, st.sampled_from(sorted(CHANGES)))
def test_p2_changing_a_folder_is_stopped_outside_the_let_through_folders(path: str, event: str) -> None:
    assert (blocked(event, (path, path)) is None) == _let_through(path)


@given(st.sampled_from(sorted(PROCESSES)))
def test_p2_starting_a_process_is_always_stopped(event: str) -> None:
    assert blocked(event, ("/usr/bin/git", ["git"])) == "a process"


@given(st.sampled_from(["import", "exec", "compile", "os.listdir", "sys._getframe", "socket.connect"]))
def test_p2_other_operations_are_left_alone(event: str) -> None:
    assert blocked(event, ("/lake/x",)) is None


@given(st.integers(min_value=0, max_value=1_000), write_modes)
def test_p2_an_open_file_descriptor_is_never_stopped(descriptor: int, mode: str) -> None:
    """`os.fdopen` creates nothing: the guard judged the file by its path when `os.open` or `mkstemp` made it.
    Hypothesis writes its constants cache that way, under `.hypothesis/` (found in mvp-split-ci task 1)."""
    assert blocked("open", (descriptor, mode, os.O_WRONLY)) is None
