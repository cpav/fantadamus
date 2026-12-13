# Implementation Plan: `mvp-gate` (Phase 3, first spec)

Status: **Approved by the owner, 2026-12-06** ("Approve the tasks") · From the approved
[requirements](requirements.md) and [design](design.md) (2026-12-06)

## How to read and run these tasks

- **One top-level task = one branch = one pull request**, named `<type>/gt-<n>-<slug>`. Sub-tasks are the steps inside
  it, each with its own test, written first and seen failing (red → green).
- **Before a task**, run `make task-check TASK=<n> SPEC=mvp-gate`. Task 1's branch makes this spec the default
  (`CURRENT_SPEC` in `scripts/checks/task_check.py`, its test of the default, and `CLAUDE.md`).
- **Work in a worktree, never in `~/Documents/fantadamus`:** the owner's schedule runs from that folder on `main`.
  Nothing under `src/` changes, so the owner's checkout and Claude Desktop need nothing until the spec is signed off.
- **Tests for this spec** live in a `gate/` folder in each test layer they need.
- **Earlier tests keep their assertions.** They may be marked (`disk`, `selftest`), moved to their layer, or set up
  from a copied round, as the design says; every one that changes is listed in its pull request and in the report
  (R5.4). A task that finds it must change an assertion stops and asks.
- **New code here is test code and `run_all.py`,** which `mutmut` doesn't cover, so each task breaks its own tests by
  hand once, as the design's testing strategy lists, and says what caught each fault.
- **Measurements** are made on the owner's Intel Mac and in CI, and reported as times and counts.

## Tasks

- [x] 1. `make mutate` again, and the override's chances
  - Branch: `fix/gt-1-mutate` · Depends on: none · ADRs: ADR-0001
  - [x] 1.1 This spec becomes the current one. The tests of what changes, seen failing: with pytest 9.2.0 locked
    beside `mutmut` 3.7, with `make mutate` passing when `uv` can't be found, and with an override's advice dropping
    its chances.
    - _Requirements: R1.2, R1.4, R2.2, R7.1, R7.2_
    - _Test: **AT-1** `tests/acceptance/gate/test_at1_mutate.py::test_at1_pytest_is_held_while_mutmut_reads_nodeid`,
      `::test_at1_a_run_that_cannot_start_fails`, `::test_at1_dependabot_skips_pytest_9_2`;
      **AT-3** `tests/unit/review/test_advice.py::test_an_overrides_advice_keeps_the_chances`;
      `tests/unit/checks/test_task_check.py` (the current spec)_
  - [x] 1.2 The hold: `"pytest>=9.1,<9.2"` in the dev group with its reason, the lockfile (pytest 9.1.1 and nothing
    else), Dependabot's rule for pytest beside libcst's and `mutmut`'s with what lifts all three, `exec @ARGV or die`
    in `make mutate`, and ADR-0001's dated note.
    - _Requirements: R1.1, R1.2, R1.3, R1.4, R7.3_
    - _Test: **AT-1** as above_
  - [x] 1.3 The selection gains `tests/property/fixes/test_record.py` and `tests/unit/fixes/test_review_log.py`.
    - _Requirements: R2.1_
    - _Test: **AT-3** `tests/acceptance/gate/test_at3_selection.py::test_at3_the_two_files_are_in_the_selection`_
  - [x] 1.4 Two named parts, `make mutate PART=engine` and `PART=rest`, both run one after the other when neither is
    named; `ONLY=` unchanged. One module run to the end on the owner's Mac (`ONLY='fantadamus.engine.odds*'`), with the
    mutation group installed from wheels alone.
    - _Requirements: R1.1, R1.5_
    - _Test: **AT-1** the run, its counts and time in the pull request; `make mutate PART=nothing` fails, naming the
      parts (`tests/acceptance/gate/test_at1_mutate.py::test_at1_an_unknown_part_fails`)_
    - 2026-12-12, on the owner's Mac: the mutation group's dependencies install from wheels alone (`uv sync
      --no-build`); `make mutate ONLY='fantadamus.engine.odds*'` ran 168 mutants to the end in 82 s, 164 caught.

- [x] 2. The disk mark
  - Branch: `test/gt-2-disk-mark` · Depends on: 1 · ADRs: none
  - [x] 2.1 The tests, seen failing: the examples by profile and kind, the guard with and without the mark, every
    disk-bound property test marked or moved, the counts in the gate and the thorough run, the new threshold's ratchet,
    and the fast loop without marked tests.
    - _Requirements: R3.1, R3.2, R3.3, R3.4, R3.5, R3.6_
    - _Test: **P1** `tests/unit/gate/test_examples.py::test_p1_examples_by_profile_and_kind`;
      **P2** `tests/unit/gate/test_guard.py::test_p2_reading_is_never_stopped`,
      `::test_p2_writing_is_stopped_outside_the_let_through_folders`,
      `::test_p2_changing_a_folder_is_stopped_outside_the_let_through_folders`,
      `::test_p2_starting_a_process_is_always_stopped`, `::test_p2_other_operations_are_left_alone`; and in a real run,
      `tests/integration/gate/test_guard.py::test_p2_an_unmarked_property_test_that_writes_fails`,
      `::test_p2_a_marked_test_is_never_stopped`, `::test_p2_reading_is_never_stopped`,
      `::test_p2_asking_for_a_temporary_folder_fails_before_it_runs`;
      **AT-4** `tests/acceptance/gate/test_at4_disk.py::test_at4_every_disk_bound_property_test_is_marked_or_moved`,
      `::test_at4_the_counts_in_the_gate_and_the_thorough_run`;
      **AT-5** `tests/acceptance/gate/test_at5_fast_loop.py::test_at5_the_fast_loop_runs_no_disk_bound_test`;
      **AT-6** `tests/acceptance/gate/test_at6_ratchet.py::test_at6_neither_count_can_fall`_
  - [x] 2.2 The `disk` mark, `disk_bound` and `examples` in `tests/hypothesis_profiles.py`, the `thorough` profile, and
    `hypothesis_disk_examples` at 100 in `config/thresholds.toml`.
    - _Requirements: R3.2, R3.3, R3.6_
    - _Test: **P1**, **AT-6** as above_
  - [x] 2.3 The guard in `tests/property/conftest.py`: the collection check and the audit hook, with `.hypothesis/`
    let through.
    - _Requirements: R3.4_
    - _Test: **P2** as above_
    - The temporary folders a test asks for are followed through its own fixtures only: every test inherits
      `tmp_path_factory` from the session's timing fixture. The guard's error isn't an `Exception`, so a test's own
      `except Exception` can't hide it.
    - Fixed after it merged: the guard acts only on the thread that runs the test. It had stopped the timing
      process's thread writing its result while that worker ran an unmarked property test, and the budget
      tests waited out their 15 minutes (found building task 4).
  - [x] 2.4 The marks on the disk-bound Hypothesis tests the guard finds, and on the three in `integration/store`; the
    three tests that run no examples moved to `tests/integration/` under the same names; the mutation selection's
    `-m "not disk"` in place of the `--ignore`s the mark covers.
    - _Requirements: R3.1, R5.4_
    - _Test: **AT-4** as above; the suite's count of tests the same before and after_
    - The guard found nine in `tests/property`, one more than the design listed (`recalibrate/test_sets.py` P4
      makes a temporary folder); `lineup/test_squads.py` P8 and `store/test_same_answers.py` P4 write nothing and
      stay unmarked. The mutation selection keeps its `--ignore`s instead of `-m "not disk"`: `mutmut` can't run
      what reaches DuckDB, and the mark is wider than that (a JSON-lines log is fine there and catches mutants).
      The moved card test's `--ignore` went with it.
  - [x] 2.5 `make test-fast` with `-m "(unit or property) and not disk"`; three runs on the owner's Mac, each under 20
    seconds. The faults by hand: the guard switched off, and the disk count read as 500.
    - _Requirements: R3.5, R7.1_
    - _Test: **AT-5** as above, and the three times in the pull request_
    - 2026-12-12, on the owner's Mac: 15.4, 17.9 and 15.4 s (34 to 43 s before). The guard switched off fails
      three of its tests; the disk count read as 500 fails AT-4's counts and P1.

- [x] 3. The thorough run, and what leaves the gate
  - Branch: `chore/gt-3-thorough` · Depends on: 2 · ADRs: ADR-0001
  - [x] 3.1 The tests, seen failing: `make check` without `sqlfluff` and without the `selftest` tests, the thorough
    group with its profile and its selection, the weekly job, and a committed `.sql` file failing.
    - _Requirements: R3.3, R4.1, R4.2, R4.3_
    - _Test: `tests/unit/gate/test_run_all.py::test_the_gate_runs_no_sqlfluff_and_no_selftest`,
      `::test_the_thorough_run_runs_every_property_test_and_the_selftests`;
      `tests/unit/gate/test_weekly.py::test_the_weekly_workflow_runs_the_thorough_set`;
      `tests/unit/test_repo_hygiene.py::test_no_sql_file_without_sqlfluff`;
      **AT-7** `tests/acceptance/gate/test_at7_tools.py::test_at7_sqlfluff_is_gone`,
      `::test_at7_phase_0s_tests_run_in_the_thorough_run_only`_
  - [x] 3.2 `make check-thorough`: the `thorough` group in `run_all.py`, and `check_env` taking the profile; the
    `thorough` job in `audit.yml`, with CI's pinned steps, read-only permissions and 10 minutes, the limit every job keeps. Run once by hand on
    the pull request's branch (`workflow_dispatch`), its time in the pull request.
    - _Requirements: R3.3_
    - _Test: as 3.1; the job's run_
  - [x] 3.3 The `selftest` mark on `test_at1_format_lint_gate` and `test_at2_type_gate`, and `make check`'s pytest
    with `-m "not selftest"`. Each still fails on its bad file, in the thorough run.
    - _Requirements: R4.3_
    - _Test: **AT-7** as above_
  - [x] 3.4 `sqlfluff` out of `run_all.py`, `.pre-commit-config.yaml`, `.sqlfluff`, the dev group and the lockfile
    (eight packages); the hygiene test for `.sql` files.
    - _Requirements: R4.1, R4.2_
    - _Test: **AT-7** and the hygiene test, as above_
    - Seen failing with a `.sql` file committed for one run. `tests/unit/checks/test_run_all.py::test_main_runs_the_named_group`
      gained the thorough group's profile; its assertion about the audit group stays.
  - [x] 3.5 `quality.md` (the lint row, the profiles, the approval of 2026-11-24, the phase gate's runs, the fast loop)
    and ADR-0001's note on `sqlfluff`.
    - _Requirements: R7.3_
    - _Test: **AT-10** `tests/acceptance/gate/test_at10_docs.py::test_at10_the_docs_name_the_thorough_run_and_the_counts`_

- [x] 4. The copied round
  - Branch: `test/gt-4-copied-round` · Depends on: 3 · ADRs: none
  - [x] 4.1 The tests, seen failing: the key, a copied round that is the built round, an asked round likewise, and the
    cached folder left as it was.
    - _Requirements: R5.1, R5.3_
    - _Test: **P3** `tests/unit/gate/test_round_key.py::test_p3_the_same_key_exactly_for_the_same_options`;
      **AT-8** `tests/integration/gate/test_copied_round.py::test_at8_a_copied_round_is_the_built_round`,
      `::test_at8_an_asked_round_copied_is_the_asked_round`, `::test_at8_a_test_changes_only_its_own_copy`,
      `::test_at8_the_fake_web_keeps_the_set_ups_requests`_
  - [x] 4.2 The set-up copied inside `a_round`: a folder per worker, the key over every option, the copy opened with
    `table=False, league=False, squad=False`, and the fake web given the set-up's requests.
    - _Requirements: R5.1, R5.3_
    - _Test: **AT-8** as above; the whole suite passes with no assertion changed_
    - Two builds aren't byte-identical: silver files take new names whenever they're written. So a copy is compared
      by its bronze, logs and robots cache, file by file, and by three answers. The set-up itself reads robots.txt
      and the statistics page, which the copy's fake web is given. All 243 tests in the files that use `a_round`
      pass, none changed.
  - [x] 4.3 `a_round(..., asked=True)` for the warm-up tests: each of the 33 checked, moved where it reads nothing the
    warm-up's own run would change, and listed with the reason where it stays.
    - _Requirements: R5.1, R5.4_
    - _Test: **AT-8** as above; the list in the pull request_
    - 31 found by script; 29 take the asked round. Two keep their own warm-up, because what they check depends on
      it: `tests/acceptance/cameos/test_share.py::test_at1_each_kind_by_hand` and
      `tests/integration/lineup/test_best_lineup.py::test_what_moved_looks_only_at_earlier_lineups`.
  - [x] 4.4 The tools registered once: measured under coverage once 4.2 and 4.3 are in; built only if it pays, with
    its test that a cached schema equals a fresh one, and otherwise recorded as waiting for the review's R4.
    - _Requirements: R5.2_
    - _Test: the measurement in the pull request; if built,
      `tests/integration/gate/test_copied_round.py::test_at8_a_cached_schema_is_a_fresh_one`_
    - Built: twenty tools' schemas took 0.16 s a test without coverage, 0.003 s from the cache
      (`tests/tool_cache.py`, `Tool.from_function` made once per code in the test session only).
  - [x] 4.5 The count of tests before and after, none skipped that ran; the set-up's time per test before and after.
    The faults by hand: the key leaving an option out, and the copy dropping the fake web's requests.
    - _Requirements: R5.4, R7.1_
    - _Test: **AT-8** the counts in the pull request, from the suite's own summary (a test asserting a count would
      break with every new test)_
    - The key without `players` fails P3; the copy without the set-up's requests fails AT-8's request test.

- [x] 5. The full mutation run, and its survivors
  - Branch: `test/gt-5-survivors` · Depends on: 4 · ADRs: none
  - [x] 5.1 Both parts on the owner's Mac, each within its 10 minutes, with their times and counts.
    - _Requirements: R1.5, R2.3_
    - _Test: **AT-2** the two runs, in the pull request_
    - 2026-12-12, on the owner's Mac: `PART=engine` in 6 min 14 s and 7 min 16 s in two runs (making all the mutants and the stats run
      included), `PART=rest` in 4 min 0 s and 3 min 40 s, each inside its 10 minutes.
  - [x] 5.2 Each survivor in code changed since 2026-11-24 (`mvp-cameos`, `mvp-next-round`, `mvp-scoreline`) applied to
    the code and run against the slower tests, then caught by a new fast test or recorded as equivalent or harmless,
    with why. A test that needs a change to `src/` stops the task and asks.
    - _Requirements: R2.3, R7.4_
    - _Test: **AT-2** the new tests, named in the pull request, and the record of the rest_
    - 263 survivors in code changed since `0346e96`. The pure test files the slices hadn't added catch 116:
      seven of `mvp-scoreline`'s and `mvp-next-round`'s, and two of `test_proposal.py`'s tests by name. Four
      new files in `tests/unit/scoreline/`, with the simulation tests put right below, catch 110 more: the fit
      by hand, the card's and the keeper's terms, the flip by the opponent's goals, and the check's and
      proposal's parts. The 37 left are equivalent or harmless, each with why in the pull request. No test
      needed a change to `src/`.
    - Found on the way: `tests/acceptance/scoreline/test_simulation.py` passed only after its module's first
      test had switched on `start_values`, and failed run alone; every test there now starts from them.
  - [x] 5.3 The run again with the new tests, and the share caught beside Phase 2's 97.7%.
    - _Requirements: R2.4_
    - _Test: **AT-2** the second run's counts_
    - 6,070 of the 6,208 mutants the fast tests reach caught; 138 survive, the 37 recorded,
      and 101 in code Phase 2's run read, unchanged since.

- [x] 6. The measurements, the report and the sign-off
  - Branch: `docs/gt-6-gate` · Depends on: 5 · ADRs: none
  - [x] 6.1 Ten CI runs of the last pull request's head, one after another, and their median; `make check` once and
    `make test-fast` three times on the owner's Mac; the summed time per layer from one `--junitxml` run.
    - _Requirements: R6.1, R6.3, R6.4_
    - _Test: **AT-9** the ten times and the median, in the report_
    - 2026-12-12: ten runs of #203's head, 174 to 351 s, median 328 s: not under 4 minutes (R6.4, in the report).
      The same commit's tests took 151 s on a fast runner and 315 s on a slow one. On the owner's Mac, back to back,
      the suite went from 412 s to 303 s; `make check` 6 min 32 s; `make test-fast` 15.2, 17.0 and 25.3 s.
  - [x] 6.2 Nothing under `src/` changed, or every answer on a copy of the owner's lake the same; no dependency added;
    the README and `product.md`.
    - _Requirements: R6.2, R7.3, R7.4_
    - _Test: **AT-10** `tests/acceptance/gate/test_at10_docs.py::test_at10_no_dependency_added`; the copy's answers if
      needed_
    - Nothing under `src/` changed from the approved tasks (`7369c0c`) to the end, so the copy's answers weren't needed.
  - [x] 6.3 The report, `docs/reports/spec-mvp-gate.md`: the numbers before and after, every test that changed and why,
    the faults by hand, the mutation runs, and, if the median isn't under 4 minutes, by how much and the next step.
    - _Requirements: R2.4, R5.4, R6.3, R6.4_
    - _Test: the report_
  - [x] 6.4 **Owner:** sign the spec off. Signed off on 2026-12-13 ("Sign off, split CI").
    - _Requirements: all_
    - _Test: the report_
