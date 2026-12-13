"""mvp-split-ci P3 and AT-4 (R1.1, R2.1, R2.3, R2.5; design C5): CI runs `make check` in parts, as parallel
jobs, and `check` passes only when every one of them passed."""

from __future__ import annotations

import itertools
from pathlib import Path
from typing import Any

import pytest
import yaml
from scripts.checks import shards
from scripts.checks._common import run_command

ROOT = Path(__file__).resolve().parents[3]
RESULTS = ["success", "failure", "cancelled", "skipped"]


def _jobs() -> dict[str, Any]:
    workflow: dict[str, Any] = yaml.safe_load(
        (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    )
    jobs: dict[str, Any] = workflow["jobs"]
    return jobs


def _runs(job: dict[str, Any]) -> list[str]:
    return [step["run"] for step in job["steps"] if "run" in step]


def _step(job: dict[str, Any], uses: str) -> dict[str, Any]:
    step: dict[str, Any] = next(step for step in job["steps"] if step.get("uses", "").startswith(uses))
    return step


def _results_step() -> dict[str, Any]:
    step: dict[str, Any] = next(
        step for step in _jobs()["check"]["steps"] if step.get("name", "").startswith("Every")
    )
    return step


def test_at4_the_jobs_and_their_needs() -> None:
    jobs = _jobs()
    assert set(jobs) == {"static", "tests", "check", "pr"}
    assert "needs" not in jobs["static"]
    assert "needs" not in jobs["tests"]  # the quick checks don't wait for the tests, nor the tests for them
    assert jobs["check"]["needs"] == ["static", "tests"]
    assert jobs["check"]["if"] == "${{ !cancelled() }}"


def test_at4_the_matrix_is_the_halves() -> None:
    strategy = _jobs()["tests"]["strategy"]
    assert strategy["matrix"]["shard"] == list(range(1, shards.SHARDS + 1))
    assert strategy["fail-fast"] is False
    assert _jobs()["tests"]["env"]["SHARD"] == "${{ matrix.shard }}"


def test_at4_each_job_runs_a_make_target() -> None:
    jobs = _jobs()
    assert _runs(jobs["static"]) == ["make setup", "make check-quick"]
    assert _runs(jobs["tests"]) == ["make setup", 'make check-shard SHARD="$SHARD"']
    assert _runs(jobs["check"])[0] == "make check-coverage"
    for name in ("static", "tests"):
        assert (
            jobs[name]["env"]["FANTADAMUS_CREATOR_IDENTITIES"]
            == "${{ secrets.FANTADAMUS_CREATOR_IDENTITIES }}"
        )


def test_at4_the_coverage_parts_travel() -> None:
    jobs = _jobs()
    upload = _step(jobs["tests"], "actions/upload-artifact@")["with"]
    assert upload["name"] == "coverage-shard-${{ matrix.shard }}"
    assert upload["path"] == ".coverage.shard-${{ matrix.shard }}"
    assert upload["include-hidden-files"] is True
    assert upload["if-no-files-found"] == "error"
    download = _step(jobs["check"], "actions/download-artifact@")
    assert download["with"] == {"pattern": "coverage-shard-*", "merge-multiple": True}
    assert download["continue-on-error"] is True  # a missing half is named by the coverage check instead


def test_at4_the_results_step_runs_whatever_came_before() -> None:
    step = _results_step()
    assert step["if"] == "${{ !cancelled() }}"
    assert step["env"] == {"STATIC": "${{ needs.static.result }}", "TESTS": "${{ needs.tests.result }}"}


@pytest.mark.parametrize(("static", "tests"), list(itertools.product(RESULTS, RESULTS)))
def test_p3_the_results_step_passes_only_when_all_succeed(static: str, tests: str) -> None:
    completed = run_command(["bash", "-c", _results_step()["run"]], env={"STATIC": static, "TESTS": tests})
    assert (completed.returncode == 0) == (static == tests == "success")
    for job, result in (("static", static), ("tests", tests)):
        assert (f"the gate's {job} job ended in {result}" in completed.stdout) == (result != "success")
