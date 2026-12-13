"""mvp-app P1 (R1.1, R1.3; design C1): for any writes and appends, each read gives the last text written or
every line appended, in order."""

from __future__ import annotations

import tempfile
from pathlib import Path

from hypothesis import given
from hypothesis import strategies as st

from fantadamus.lake.files import LocalFiles
from tests.hypothesis_profiles import disk_bound

TEXT = st.text(alphabet=st.characters(codec="utf-8", exclude_characters="\r\n"), max_size=20)
KINDS, PATHS = st.sampled_from(["write", "append"]), st.sampled_from(["a", "b/c"])
STEPS = st.lists(st.tuples(KINDS, PATHS, TEXT), max_size=12)


@disk_bound
@given(STEPS)
def test_p1_each_read_gives_what_was_written(steps: list[tuple[str, str, str]]) -> None:
    with tempfile.TemporaryDirectory() as folder:
        files = LocalFiles(Path(folder))
        expected: dict[str, str] = {}
        for kind, path, text in steps:
            if kind == "write":
                files.write(path, text)
                expected[path] = text
            else:
                files.append(path, text)
                expected[path] = expected.get(path, "") + text + "\n"
            assert files.read(path) == expected[path]
