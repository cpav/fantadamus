"""mvp-gate AT-4 (R3.1 to R3.4): every disk-bound property test is marked, or moved to the integration layer
if it runs no examples, and runs 100 examples in the pull-request gate and 500 in the thorough run (design
C3). That an unmarked property test which writes fails is `tests/integration/gate/test_guard.py`."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from scripts.checks._common import run_command

ROOT = Path(__file__).resolve().parents[3]
MARKED = {
    "tests/property/alerts/test_check.py::test_p1_nothing_outside_the_window",
    "tests/property/app/test_files.py::test_p1_each_read_gives_what_was_written",  # mvp-app
    # mvp-cold-start: two homes, each with its copies
    "tests/property/cold_start/test_same_lake.py::test_at5_the_same_lake_as_a_collector_that_copies_everything",
    "tests/property/cold_start/test_same_lake.py::test_p2_damage_to_the_copy_costs_no_record_and_no_row",
    "tests/property/collect/test_fetch.py::test_p1_one_request_per_second",
    "tests/property/online/test_lake_copy.py::test_p4_the_copy_is_the_lake",  # mvp-online: the lake's copy
    "tests/property/online/test_s3_files.py::test_p1_no_change_is_lost_silently",  # mvp-online: moto spools
    "tests/property/collect/test_fetch.py::test_p2_robots_never_broken",
    "tests/property/collect/test_forecast.py::test_p6_no_new_facts_no_movement",
    "tests/property/collect/test_read_page.py::test_p8_only_listed_addresses",
    "tests/property/fixes/test_retry.py::test_p2_one_robots_try_a_run_and_no_page_requested",
    "tests/property/recalibrate/test_sets.py::test_p4_same_set",
    "tests/property/review/test_record.py::test_p5_append_only",
    "tests/property/submissions/test_kept.py::test_p1_each_submission_reported_stored_is_there_once",
    "tests/property/xy/test_decision_log.py::test_p8_log_only_grows",
    "tests/integration/store/test_append.py::test_p1_appending_gives_what_a_rebuild_gives",
    "tests/integration/store/test_newest.py::test_p5_the_newest_submission_and_nothing_later",
    "tests/integration/store/test_stopped.py::test_p3_a_stopped_store_is_healed_by_the_next",
}
MOVED = {
    "tests/property/cards/test_card.py": "tests/integration/cards/test_card.py",
    "tests/property/sources/test_no_number_moves.py": "tests/integration/sources/test_no_number_moves.py",
}


def _python(*args: str, profile: str = "ci") -> str:
    env = {**os.environ, "HYPOTHESIS_PROFILE": profile, "PYTHONPATH": str(ROOT)}
    completed = run_command([sys.executable, *args], cwd=ROOT, env=env, timeout=120)
    assert completed.returncode == 0, completed.stderr
    return completed.stdout


def test_at4_every_disk_bound_property_test_is_marked_or_moved() -> None:
    listed = _python("-m", "pytest", "--collect-only", "-p", "no:cacheprovider", "-m", "disk", "tests")
    collected = {line.split("[")[0] for line in listed.splitlines() if "::" in line}
    assert collected == MARKED
    for old, new in MOVED.items():
        assert not (ROOT / old).exists()
        assert (ROOT / new).exists()


COUNT = """
import tests.conftest
from tests.property.xy.test_decision_log import test_p8_log_only_grows as disk
from tests.property.test_hashing import test_hash_canonical as pure

print(disk._hypothesis_internal_use_settings.max_examples)
print(pure._hypothesis_internal_use_settings.max_examples)
"""


def test_at4_the_counts_in_the_gate_and_the_thorough_run() -> None:
    assert _python("-c", COUNT, profile="ci").split() == ["100", "500"]
    assert _python("-c", COUNT, profile="thorough").split() == ["500", "500"]
