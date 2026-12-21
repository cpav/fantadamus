# Implementation Plan: `mvp-confirmed` (between Phase 3 and v1)

Status: **Approved by the owner, 2026-12-21**, with the requirements (decision 3) · From the approved
[requirements](requirements.md) and [design](design.md)

## How to read and run these tasks

- **One top-level task = one branch = one pull request**, named `<type>/cf-<n>-<slug>`. Each sub-task's test is
  written first and seen failing (red → green).
- **Before a task**, run `make task-check TASK=<n> SPEC=mvp-confirmed`. Task 1's branch makes this spec the default.
- **Work in a worktree, never in `~/Documents/fantadamus`.**
- **Steps marked Owner** need the owner: the deploy's plan approved in chat.

## Tasks

- [ ] 1. An unchanged page is stored again after 7 days
  - Branch: `fix/cf-1-restore` · Depends on: none · ADRs: none
  - [ ] 1.1 This spec becomes the current one. `RESTORE_AFTER`, and the collector's look-back from it: an unchanged
    page read 6 days after its stored read is confirmed, 8 days after it's stored again with the same facts; the
    takers' case read daily for three weeks never leaves an answer without them.
    - _Requirements: R1.1, R1.2, R1.3, R1.4, R2.1_
    - _Test: **AT-1**, **AT-2** `tests/integration/confirmed/test_restore.py`; **AT-3** (P1)
      `tests/property/confirmed/test_restore.py`; `tests/unit/checks/test_task_check.py`_
  - [ ] 1.2 Every answer on a fresh copy of the owner's home compared; no new dependency or AWS resource.
    - _Requirements: R2.2, R2.3_
    - _Test: **AT-4**, the answers tool, counts in the pull request_

- [ ] 2. The deploy, the online check and the report
  - Branch: `docs/cf-2-report` · Depends on: 1 · ADRs: none
  - [ ] 2.1 **Owner:** approve the plan of `make deploy`; the agent deploys and runs the smoke test, before 29 December.
    - _Requirements: R2.4_
    - _Test: the deploy's plan line and the smoke test, in the report_
  - [ ] 2.2 The European fixtures page stored again before 29 December, from the collection log by counts; the report.
    - _Requirements: R2.4_
    - _Test: **AT-5**, in the report_
  - [ ] 2.3 **Owner:** sign the spec off.
    - _Requirements: all_
    - _Test: the report_
