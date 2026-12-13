# Implementation Plan: `mvp-split-ci` (Phase 3, second spec)

Status: **Approved by the owner, 2026-12-13** ("approve draft tasks and start them all") · From the approved
[requirements](requirements.md) and [design](design.md) (2026-12-13)

## How to read and run these tasks

- **One top-level task = one branch = one pull request**, named `<type>/sc-<n>-<slug>`. Sub-tasks are the steps inside
  it, each with its own test, written first and seen failing (red → green).
- **Before a task**, run `make task-check TASK=<n> SPEC=mvp-split-ci`. Task 1's branch makes this spec the default
  (`CURRENT_SPEC` in `scripts/checks/task_check.py`, its test of the default, and `CLAUDE.md`).
- **Work in a worktree, never in `~/Documents/fantadamus`:** the owner's schedule runs from that folder on `main`.
  Nothing under `src/` changes, so the owner's checkout and Claude Desktop need nothing until the spec is signed off.
- **Tests for this spec** live in a `split/` folder in each test layer they need.
- **Earlier tests keep their assertions,** except the two workflow tests the design's new jobs replace
  (`tests/unit/test_ci_workflow.py::test_check_job_runs_make_check`, which asserted one job running `make check`, and
  `tests/unit/gate/test_weekly.py`'s comparison with `check`'s steps); both are listed in task 3's pull request and in
  the report. A task that finds it must change any other assertion stops and asks.
- **New code here is `scripts/checks/` and test code,** which `mutmut` doesn't cover, so each task breaks its own code
  by hand once, as the design's testing strategy lists, and says what caught each fault.

## Tasks

- [x] 1. The split and its times
  - Branch: `feat/sc-1-split` · Depends on: none · ADRs: none
  - [x] 1.1 This spec becomes the current one. The tests, seen failing: the units with the budget files together, the
    median for a missing file, `assign` (P1, P2), times read from a JUnit record, `--shard` and its errors, and the
    plugin on a small tree of test files.
    - _Requirements: R1.1, R1.2, R1.3, R1.4, R4.1_
    - _Test: **P1** `tests/property/split/test_assign.py::test_p1_every_unit_in_exactly_one_half`,
      `::test_p1_the_order_does_not_matter`; **P2** `::test_p2_the_halves_differ_by_at_most_the_largest_unit`;
      `tests/unit/split/test_shards.py`; **AT-1** `tests/integration/split/test_plugin.py::test_at1_the_halves_are_disjoint_and_whole`,
      `::test_at1_a_new_file_lands_in_one_half`, `::test_at1_the_budget_files_stay_together`,
      `::test_at1_a_half_without_a_budget_test_starts_no_timing_process`; `tests/unit/checks/test_task_check.py`
      (the current spec); `tests/unit/gate/test_guard.py::test_p2_an_open_file_descriptor_is_never_stopped`_
    - Found here: `mvp-gate`'s guard stopped `os.fdopen` of a file it had already let through by its path, as
      Hypothesis writes its constants cache under `.hypothesis/`. It showed only when a module was first imported
      in the middle of a run; the guard now lets an open by descriptor through.
  - [x] 1.2 `scripts/checks/shards.py` with `SHARDS = 2`, `tests/shard_plugin.py` loaded by the root conftest, `make
    shard-times`, and `tests/shard_times.json` from a run on the owner's Mac.
    - _Requirements: R1.3, R1.5_
    - _Test: **AT-2** `tests/acceptance/split/test_at2_balance.py::test_at2_the_committed_times_balance`,
      `::test_at2_the_number_of_halves_is_set_once`_
    - The plugin times the files itself (`--record-shard-times`), summing each test's reports as they reach the
      controller, instead of reading a JUnit record: the budget files come from the same collection, and no XML is
      parsed. `make shard-times` leaves out the balance test, which checks the list it writes.
  - [x] 1.3 The real suite collected whole and in each half, on the owner's Mac: the node ids of the halves are
    disjoint and together the whole's, and every budget test is in one half.
    - _Requirements: R1.2, R1.4_
    - _Test: **AT-1** the counts, in the pull request and the report_
    - 2026-12-13: 1,932 tests collected whole, 799 in the first half and 1,133 in the second, none in both; all eight
      budget files in the first. The list's 367 files sum 1,427 s; the halves 713.5 s each.

- [x] 2. The coverage parts, the groups and the runner's line
  - Branch: `feat/sc-2-parts` · Depends on: 1 · ADRs: none
  - [x] 2.1 The tests, seen failing: the coverage check with a missing part, with two parts added up, and below each
    floor; the groups that together are `make check`; the runner's line read from `/proc/cpuinfo`.
    - _Requirements: R2.2, R2.3, R3.2_
    - _Test: **AT-3** `tests/unit/split/test_coverage_parts.py::test_at3_a_missing_part_is_named`,
      `::test_at3_two_parts_add_up`, `::test_at3_below_a_floor_fails`; **AT-4**
      `tests/unit/split/test_groups.py::test_at4_the_parts_are_exactly_make_check`; `tests/unit/split/test_runner.py`_
  - [x] 2.2 `run_all.py`'s groups `quick`, `shard-<i>` and `coverage`, `Check`'s environment, the coverage check's
    `--parts`, `relative_files`, and `make check-quick`, `make check-shard SHARD=<i>` and `make check-coverage`.
    - _Requirements: R2.1, R2.2, R2.3, R3.2_
    - _Test: as 2.1, and `tests/unit/checks/test_run_all.py` as it stands;
      `tests/unit/split/test_groups.py::test_a_checks_own_environment_reaches_its_command`_
    - The coverage check with no arguments still gates on `coverage.json` as the tests left it, as Phase 0's
      `tests/unit/checks/test_entry_points.py` runs every check module.
  - [x] 2.3 `make check` on the owner's Mac, before and after: every check in one command, one line each, within 10%.
    - _Requirements: R2.4_
    - _Test: **AT-5** the two times, in the pull request and the report_
    - 2026-12-13, on the owner's Mac: `make check` 365 s on task 1's branch, 337 s on this one; 18 lines, one per
      check. CI's path tried on the Mac too: the first half 1,169 tests in 190 s, the second 777 in 178 s, the
      coverage added up in 3 s to the same totals as `make check`'s.

- [x] 3. The workflow
  - Branch: `chore/sc-3-workflow` · Depends on: 2 · ADRs: none
  - [x] 3.1 The tests, seen failing: the four jobs and their needs, the matrix against `SHARDS`, the limits, the pins,
    no `${{ }}` inside a `run`, the coverage parts uploaded and downloaded, and `check`'s results step on every result.
    - _Requirements: R1.1, R2.1, R2.3, R2.5, R4.1_
    - _Test: **P3** `tests/unit/split/test_workflow.py::test_p3_the_results_step_passes_only_when_all_succeed`;
      **AT-4** `::test_at4_the_jobs_and_their_needs`, `::test_at4_the_matrix_is_the_halves`,
      `::test_at4_each_job_runs_a_make_target`, `::test_at4_the_coverage_parts_travel`;
      `tests/unit/test_ci_workflow.py`; `tests/unit/gate/test_weekly.py`_
    - Against the old workflow, 23 of them failed. The two earlier tests that change:
      `test_check_job_runs_make_check`, now `test_the_jobs_run_make_checks_parts`, asserted one job running `make
      check`; `test_weekly`'s comparison now uses `static`'s set-up, as `check` adds up the coverage instead.
  - [x] 3.2 `.github/workflows/ci.yml` with `static`, `tests` (1 and 2), `check` and `pr`; the runbook's line about
    `check`.
    - _Requirements: R1.1, R2.1, R2.5, R4.2_
    - _Test: as 3.1, and the pull request's own run: four jobs, `check` and `pr` green_
    - `quality.md` says how CI runs `make check`'s parts here, with the workflow, rather than in task 4.
  - [x] 3.3 A draft pull request with one test made to fail in the second half: `check` fails on GitHub, naming the
    half; then it is closed unmerged.
    - _Requirements: R2.5_
    - _Test: **AT-4** the run's link, in the report_
    - 2026-12-13, #210: in [run 49086594832](https://github.com/cpav/fantadamus/actions/runs/49086594832) only `tests
      (2)` failed; `check` failed with "no coverage from shard-2: did its tests run?" and "the gate's tests job ended
      in failure". A first try had also failed `static`, since mypy rejects `assert 1 == 2`. Closed unmerged.

- [x] 4. The measurements, the docs, the report and the sign-off
  - Branch: `docs/sc-4-measure` · Depends on: 3 · ADRs: none
  - [x] 4.1 Ten CI runs of the last pull request's head, one after another: each run's time, each job's time and
    runner, the median; three halves if two miss 4 minutes (R3.3).
    - _Requirements: R3.1, R3.3, R3.4_
    - _Test: **AT-6** the ten times and the median, in the report_
    - 2026-12-13: ten runs of #211's head, 149 to 208 s, median 185 s, all passed: two halves are enough.
  - [x] 4.2 Nothing under `src/` changed; no check left the gate and no threshold moved; `quality.md`, the README and
    `product.md`.
    - _Requirements: R2.6, R4.2, R4.3_
    - _Test: **AT-7** `tests/acceptance/split/test_at7_docs.py`_
  - [x] 4.3 The report, `docs/reports/spec-mvp-split-ci.md`: the numbers before and after, the halves, the runners, the
    faults by hand, and what comes next.
    - _Requirements: R3.4_
    - _Test: the report_
  - [x] 4.4 **Owner:** sign the spec off. Signed off on 2026-12-13 ("Sign off, go on").
    - _Requirements: all_
    - _Test: the report_
