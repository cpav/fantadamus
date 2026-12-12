"""mvp-gate P2 and AT-4 (R3.4): the property layer's guard inside a real test run (design C3). Small tests are
written into a temporary project wired as `tests/property/conftest.py` is, and run in a process of their own,
so that this run's own guard stays out of it."""

from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
CONFTEST = """
import pytest
from tests import disk_guard

disk_guard.install()


@pytest.fixture(autouse=True)
def _pure(request):
    with disk_guard.pure(request.node):
        yield
"""
TESTS = """
import os
import subprocess
import threading
from pathlib import Path

import pytest


def test_writes():
    Path("out.txt").write_text("x")


def test_makes_a_folder():
    os.mkdir("lake")


def test_starts_a_process():
    subprocess.run(["true"], check=False)


def test_swallows_the_error():
    try:
        Path("out.txt").write_text("x")
    except Exception:
        pass


@pytest.mark.disk
def test_marked():
    Path("ok.txt").write_text("x")
    os.mkdir("lake")
    subprocess.run(["true"], check=False)


def test_reads():
    assert Path(__file__).read_text()


def test_another_thread_writes():
    # As the timing process's thread does, in whichever worker started it, while this worker runs a test.
    done = threading.Event()

    def write():
        Path("from-another-thread.txt").write_text("x")
        done.set()

    threading.Thread(target=write).start()
    assert done.wait(5)


def test_the_hypothesis_database():
    os.makedirs(".hypothesis/examples", exist_ok=True)
    Path(".hypothesis/examples/x").write_text("x")


def test_asks_for_a_folder(tmp_path):
    pass


@pytest.fixture(scope="module")
def lake(tmp_path_factory):
    return tmp_path_factory.mktemp("lake")


def test_asks_through_a_fixture(lake):
    pass
"""


@pytest.fixture
def outcome(pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch) -> pytest.RunResult:
    monkeypatch.setenv("PYTHONPATH", str(ROOT))
    pytester.makeini("[pytest]\nmarkers =\n    disk: a disk-bound property test\n")
    pytester.makeconftest(CONFTEST)
    pytester.makepyfile(test_inner=TESTS)
    return pytester.runpytest_subprocess("-p", "no:cacheprovider", "-rA")


def _failed(result: pytest.RunResult) -> set[str]:
    flagged = (line for line in result.outlines if line.startswith(("FAILED", "ERROR")))
    return {line.split("::")[1].split(" ")[0] for line in flagged}


def test_p2_an_unmarked_property_test_that_writes_fails(outcome: pytest.RunResult) -> None:
    assert {"test_writes", "test_makes_a_folder", "test_starts_a_process"} <= _failed(outcome)
    assert "test_swallows_the_error" in _failed(outcome)  # its own `except Exception` can't hide it
    assert "disk_bound" in outcome.stdout.str()


def test_p2_a_marked_test_is_never_stopped(outcome: pytest.RunResult) -> None:
    assert "test_marked" not in _failed(outcome)


def test_p2_reading_is_never_stopped(outcome: pytest.RunResult) -> None:
    assert {"test_reads", "test_the_hypothesis_database"}.isdisjoint(_failed(outcome))
    outcome.assert_outcomes(passed=4, failed=4, errors=2)


def test_p2_another_threads_writes_are_not_the_tests(outcome: pytest.RunResult) -> None:
    """The timing process writes its result from a thread of the worker that started it, while that worker
    runs other tests; the guard stopped it once, and the budget tests waited out their 15 minutes."""
    assert "test_another_thread_writes" not in _failed(outcome)


def test_p2_asking_for_a_temporary_folder_fails_before_it_runs(outcome: pytest.RunResult) -> None:
    assert {"test_asks_for_a_folder", "test_asks_through_a_fixture"} <= _failed(outcome)
    assert "test_asks_for_a_folder asks for tmp_path" in outcome.stdout.str()
    assert "test_asks_through_a_fixture asks for tmp_path_factory:" in outcome.stdout.str()
