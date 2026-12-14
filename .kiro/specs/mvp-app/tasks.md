# Implementation Plan: `mvp-app` (Phase 3, third spec)

Status: **Approved by the owner, 2026-12-13** ("approve draft tasks and execute all tasks") · From the approved
[requirements](requirements.md) and [design](design.md) (2026-12-13)

## How to read and run these tasks

- **One top-level task = one branch = one pull request**, named `<type>/ap-<n>-<slug>`. Sub-tasks are the steps inside
  it, each with its own test, written first and seen failing (red → green).
- **Before a task**, run `make task-check TASK=<n> SPEC=mvp-app`. Task 1's branch makes this spec the default
  (`CURRENT_SPEC` in `scripts/checks/task_check.py`, its test of the default, and `CLAUDE.md`).
- **Work in a worktree, never in `~/Documents/fantadamus`:** the owner's schedule runs from that folder on `main`.
- **Tests for this spec** live in an `app/` folder in each test layer they need.
- **Every task that moves code compares the answers** (design C12): `python -m scripts.tools.answers record` on a fresh
  copy of the owner's home, on `main` and on the branch, then `compare`; the pull request gives the counts. A
  difference stops the task. The only one allowed is task 5's renamed field.
- **Earlier tests keep their assertions.** A test whose import path changes, or whose harness drops its own wiring for
  the real one, is listed in its pull request (R8.2). A task that finds it must change an assertion stops and asks.
- **The answers' data stays on the Mac,** under `data/private/`; pull requests and reports give counts and field
  paths only.

## Tasks

- [x] 1. Files, the home and the answers' script
  - Branch: `refactor/ap-1-files-home` · Depends on: none · ADRs: none
  - [x] 1.1 This spec becomes the current one. The answers' script, `scripts/tools/answers.py` (`record`, `compare`),
    with its tests on synthetic answers: counts, the first differing field's path, the one allowed field; then the
    "before" recorded on a copy of the owner's home.
    - _Requirements: R8.1, R9.1_
    - _Test: `tests/unit/app/test_answers.py`; `tests/unit/checks/test_task_check.py` (the current spec)_
    - 2026-12-13: 130 answers on a copy of the owner's home (75 outlooks, 30 cards, 12 comparisons, 3 lineups, 3
      overviews, 2 reviews, 5 calibration reports), in under two minutes; two recordings of the same code identical.
  - [x] 1.2 `Files`, `LocalFiles`, `JsonFile`, `JsonlLog`; the rules, squads, fielded lineups, calibration store, the
    four logs and the robots cache on them, each keeping its methods, names, places and formats.
    - _Requirements: R1.1, R1.2, R1.3_
    - _Test: **P1** `tests/property/app/test_files.py`; **AT-1** `tests/unit/app/test_files.py`,
      `tests/acceptance/app/test_at1_files.py::test_at1_no_module_but_files_opens_a_private_file`_
  - [x] 1.3 `Stores.at(home)`, `DEFAULT_HOME`, and `--home` in place of `--lake` for every command.
    - _Requirements: R2.1, R2.2, R2.3_
    - _Test: **AT-2** `tests/acceptance/app/test_at2_home.py`_
  - [x] 1.4 The answers compared, before and after.
    - _Requirements: R8.1, R8.2_
    - _Test: **AT-9** the counts, in the pull request_
    - 2026-12-13: 130 of 130 answers identical, before (`main`) and after, on fresh copies of the owner's home.

- [x] 2. The application, wired once
  - Branch: `refactor/ap-2-app` · Depends on: 1 · ADRs: none
  - [x] 2.1 The tests, seen failing: `mcp/` holds the server and the tools only, and nothing outside it imports it
    but `serve`; one application serves two users apart; no harness registers a tool; the tools and their inputs
    match the README's and the agent prompt's list; a tool wired to the wrong use case fails.
    - _Requirements: R3.1, R3.2, R3.3, R4.1, R4.2_
    - _Test: **AT-3** `tests/acceptance/app/test_at3_adapters.py`; **P2**, **AT-4**
      `tests/integration/app/test_two_users.py`; **AT-5** `tests/acceptance/app/test_at5_wired_once.py`_
  - [x] 2.2 `advice/` with `app.py`, `facts.py`, `answers.py`, `lineup.py`, `squad.py`, `cards.py`, `review.py`,
    `alerts.py`, `calibrate.py` and `pages.py`; `Config`, `App`, `build_app`, `register_tools` and the user per call;
    `mcp/tools/` as descriptions and calls; the command line on `advice/`.
    - _Requirements: R3.1, R3.2, R3.3, R4.1_
    - _Test: as 2.1, and the whole suite_
  - [x] 2.3 The harnesses on `build_app` and `register_tools`, without their own wiring.
    - _Requirements: R4.1_
    - _Test: as 2.1; the harnesses' tests as they stand_
  - [x] 2.4 The answers compared, before and after.
    - _Requirements: R8.1, R8.2_
    - _Test: **AT-9** the counts, in the pull request_
    - 2026-12-13: the move, 130 of 130 answers identical; then the wiring, 152 of 152 (the answers and the 22
      tools' input schemas), on fresh copies of the owner's home.

- [x] 3. One way to gather and to price
  - Branch: `refactor/ap-3-gather-price` · Depends on: 2 · ADRs: none
  - [x] 3.1 The tests, seen failing: calibration calls none of `availability`, `penalty_order`, `penalty_share`;
    `real_points` (P4); `real_counts` covers every `EventName`; the model, the simulation and the review price the same
    counts the same way.
    - _Requirements: R6.1, R6.2, R6.3_
    - _Test: **AT-7** `tests/acceptance/app/test_at7_gather_price.py`; **P4** `tests/property/app/test_real_points.py`_
  - [x] 3.2 `MatchRows` for an answer and for calibration (design C5, as changed); `real_points` in
    `engine/points.py` and the review's `real_counts`; the review's loop and its copy of the bonuses gone.
    - _Requirements: R6.1, R6.2_
    - _Test: as 3.1_
  - [x] 3.3 The answers and every scored round's calibration report compared, before and after.
    - _Requirements: R8.1_
    - _Test: **AT-9** the counts, in the pull request_
    - 2026-12-13: 152 of 152 identical, the five calibration reports among them, on fresh copies of the owner's home.

- [x] 4. One registry, one name per fact, and an old home moved
  - Branch: `refactor/ap-4-registry` · Depends on: 3 · ADRs: none
  - [x] 4.1 The tests, seen failing: a page added in a test registry is read, timed and offered; each table's derived
    SQL equals today's (P3); a home in the old layout is moved once, keeping every bronze file (P5); the `collect`
    tool and the collector can't disagree.
    - _Requirements: R5.1, R5.2, R5.3, R5.4, R5.5_
    - _Test: **AT-6** `tests/acceptance/app/test_at6_registry.py`; **P3** `tests/property/app/test_derived_sql.py`;
      **P5** `tests/integration/app/test_move.py`_
  - [x] 4.2 `domains/registry.py`, `Read[P]`, the collector's one loop, and the tables derived from it.
    - _Requirements: R5.1, R5.2, R5.5_
    - _Test: as 4.1, and the collector's tests as they stand_
  - [x] 4.3 `Table.of`: each table's SQL from its row model, after the comparison with today's passes.
    - _Requirements: R5.3_
    - _Test: **P3** as 4.1_
  - [x] 4.4 One name per fact; the contracts under `contracts/<domain>/`, the contracts check taught the move; the
    one-time move with its copy, tried on a copy of the owner's home.
    - _Requirements: R5.4_
    - _Test: **P5** as 4.1; the move's counts on the copy, in the pull request_
  - [x] 4.5 The answers compared, before and after, on a home moved by 4.4.
    - _Requirements: R8.1_
    - _Test: **AT-9** the counts, in the pull request_

- [x] 5. The small copies and leftovers
  - Branch: `refactor/ap-5-copies` · Depends on: 4 · ADRs: none
  - [x] 5.1 The tests, seen failing: each copy and leftover of design C10 gone, with a test that finds it again where
    it can; one list of scorers; the card's `p_scores_in_match`.
    - _Requirements: R7.1, R7.2_
    - _Test: **AT-8** `tests/acceptance/app/test_at8_copies.py`_
  - [x] 5.2 The merges and removals of C10; C11's one list of scorers and the renamed field, in the answer formats and
    the agent prompt.
    - _Requirements: R7.1, R7.2_
    - _Test: as 5.1_
  - [x] 5.3 The answers compared, before and after: the renamed field the one difference.
    - _Requirements: R7.2, R8.1_
    - _Test: **AT-9** the counts, in the pull request_

- [x] 6. The measurements, the docs, the report and the sign-off
  - Branch: `docs/ap-6-report` · Depends on: 5 · ADRs: none
  - [x] 6.1 Ten CI runs of the last pull request's head and their median; `make test-fast` three times on the owner's
    Mac.
    - _Requirements: R8.3_
    - _Test: **AT-10** the times, in the report_
  - [x] 6.2 No package added; `structure.md`, `tech.md`, the README and `product.md`.
    - _Requirements: R9.1, R9.3_
    - _Test: **AT-11** `tests/acceptance/app/test_at11_docs.py`_
  - [x] 6.3 The report, `docs/reports/spec-mvp-app.md`: what moved, the answers' counts at each task, the tests that
    changed and why, and what comes next.
    - _Requirements: R8.1, R8.2_
    - _Test: the report_
  - [x] 6.4 **Owner:** sign the spec off. _Signed off 2026-12-14._
    - _Requirements: all_
    - _Test: the report_
