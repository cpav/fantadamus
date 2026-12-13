"""mvp-split-ci AT-1 (R1.1, R1.2, R1.4; design C1, C2): `--shard` on a small tree of test files, run through
pytester with the plugin loaded as the root conftest loads it."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from scripts.checks import shards

CONFTEST = """
import json
from pathlib import Path

import pytest


@pytest.fixture
def timings():
    return {}


@pytest.fixture(scope="session", autouse=True)
def _items_seen(request):
    # What `_timings_begun` reads in the real conftest to decide whether to start the timing process.
    Path("session_items.json").write_text(json.dumps([item.nodeid for item in request.session.items]))
"""
PLAIN = "def test_one():\n    pass\n\n\ndef test_two():\n    pass\n"
BUDGET = "def test_budget(timings):\n    assert timings == {}\n"
SECONDS = {
    "test_a.py": 9.0,
    "test_b.py": 7.0,
    "test_c.py": 5.0,
    "test_d.py": 3.0,
    "test_f.py": 2.0,
    "test_g.py": 2.0,
}
BUDGET_FILES = frozenset({"test_f.py", "test_g.py"})


@pytest.fixture
def tree(pytester: pytest.Pytester) -> pytest.Pytester:
    pytester.makeconftest(CONFTEST)
    pytester.makepyfile(test_a=PLAIN, test_b=PLAIN, test_c=PLAIN, test_d=PLAIN, test_f=BUDGET, test_g=BUDGET)
    shards.dump(shards.Times(SECONDS, BUDGET_FILES), pytester.path / "times.json")
    return pytester


def _run(tree: pytest.Pytester, *args: str) -> pytest.RunResult:
    return tree.runpytest(
        "-p", "tests.shard_plugin", "-p", "no:cacheprovider", "--shard-times", "times.json", *args
    )


def _collected(tree: pytest.Pytester, *args: str) -> set[str]:
    result = _run(tree, "--collect-only", "-q", *args)
    return {line for line in result.outlines if "::" in line}


def _files(nodeids: set[str]) -> set[str]:
    return {nodeid.split("::")[0] for nodeid in nodeids}


def test_at1_the_halves_are_disjoint_and_whole(tree: pytest.Pytester) -> None:
    whole = _collected(tree)
    first, second = _collected(tree, "--shard", "1/2"), _collected(tree, "--shard", "2/2")
    assert first
    assert second
    assert first.isdisjoint(second)
    assert first | second == whole
    assert len(whole) == 10


def test_at1_a_new_file_lands_in_one_half(tree: pytest.Pytester) -> None:
    tree.makepyfile(test_new=PLAIN)
    first, second = _collected(tree, "--shard", "1/2"), _collected(tree, "--shard", "2/2")
    assert ("test_new.py" in _files(first)) != ("test_new.py" in _files(second))


def test_at1_the_budget_files_stay_together(tree: pytest.Pytester) -> None:
    halves = [_files(_collected(tree, "--shard", f"{index}/2")) for index in (1, 2)]
    assert all(BUDGET_FILES.issubset(half) or BUDGET_FILES.isdisjoint(half) for half in halves)


def test_at1_a_half_without_a_budget_test_starts_no_timing_process(tree: pytest.Pytester) -> None:
    seen = []
    for index in (1, 2):
        _run(tree, "--shard", f"{index}/2").assert_outcomes(
            passed=len(_collected(tree, "--shard", f"{index}/2"))
        )
        seen.append(_files(set(json.loads((tree.path / "session_items.json").read_text(encoding="utf-8")))))
    without = [half for half in seen if BUDGET_FILES.isdisjoint(half)]
    assert len(without) == 1  # the other half has both budget files, and only it would start the process


def test_a_wrong_shard_stops_the_run_before_any_test(tree: pytest.Pytester) -> None:
    result = _run(tree, "--shard", "3/2")
    assert result.ret == pytest.ExitCode.USAGE_ERROR
    assert "--shard 3/2: 3 isn't one of 1 to 2" in result.stderr.str()


def test_without_shard_the_run_is_unchanged(tree: pytest.Pytester) -> None:
    _run(tree).assert_outcomes(passed=10)


def test_the_record_times_each_file_and_names_the_budget_files(tree: pytest.Pytester) -> None:
    _run(tree, "--record-shard-times", "recorded.json").assert_outcomes(passed=10)
    recorded = shards.load(tree.path / "recorded.json")
    assert set(recorded.seconds) == set(SECONDS)
    assert recorded.budget == BUDGET_FILES
    assert all(seconds >= 0 for seconds in recorded.seconds.values())


def test_the_record_is_written_once_however_many_workers(tree: pytest.Pytester) -> None:
    _run(tree, "-n", "2", "--record-shard-times", "recorded.json").assert_outcomes(passed=10)
    assert shards.load(Path(tree.path / "recorded.json")).budget == BUDGET_FILES
