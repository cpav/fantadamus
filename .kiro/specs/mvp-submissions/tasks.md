# Implementation Plan: `mvp-submissions` (between Phase 3 and v1)

Status: **Covered by the owner's approval of 2027-01-01** ("approve build it and deploy it now before round 17") · From
the approved [requirements](requirements.md) and the [design](design.md)

## How to read and run these tasks

- **One top-level task = one branch = one pull request**, named `<type>/sb-<n>-<slug>`. Each sub-task's test is
  written first and seen failing (red → green).
- **Before a task**, run `make task-check TASK=<n> SPEC=mvp-submissions`. Task 1's branch makes this spec the default.
- **Work in a worktree, never in `~/Documents/fantadamus`.**
- **Steps marked Owner** need the owner: the deploy's plan approved in chat.

## Tasks

- [x] 1. A submission online goes to the collector, and is kept and shared
  - Branch: `feat/sb-1-hand-over` · Depends on: none · ADRs: none
  - [x] 1.1 This spec becomes the current one. The collector stores a submission once and publishes it.
    - _Requirements: R1.2, R1.3, R1.4, R2.3, R4.1_
    - _Test: `tests/integration/submissions/test_collector.py`; `tests/unit/checks/test_task_check.py`_
  - [x] 1.2 The endpoint hands each submission over, waits while the collector is busy, and never reports one stored
    that isn't.
    - _Requirements: R1.1, R1.2, R1.4, R2.1, R2.2, R2.4, R2.6_
    - _Test: **AT-1** to **AT-4**, **AT-6** `tests/acceptance/submissions/test_submissions.py`; **AT-5** (P1)
      `tests/property/submissions/test_kept.py`_
  - [x] 1.3 A refresh holds while the collector publishes.
    - _Requirements: R1.2, R2.4_
    - _Test: `tests/integration/submissions/test_refresh.py`_
  - [x] 1.4 The alerts look back by when the news was stored.
    - _Requirements: R3.1, R3.2_
    - _Test: **AT-7** `tests/integration/submissions/test_alerts.py`; `mvp-online` task 11's tests unchanged_
  - [x] 1.5 The time budget measured; the answers on a fresh copy of the home compared; the docs.
    - _Requirements: R2.1, R4.2, R4.3, R4.5_
    - _Test: **AT-8** the answers tool and `tests/infra/test_plan_snapshot.py`; **AT-10**
      `tests/acceptance/submissions/test_docs.py`; the times, in the design_

- [ ] 2. The deploy, the online check and the report
  - Branch: `docs/sb-2-report` · Depends on: 1 · ADRs: none
  - [x] 2.1 **Owner:** approve the plan of `make deploy`, before round 17's deadline; the smoke test passes.
    - _Requirements: R4.4_
    - _Test: the deploy's plan line and the smoke test, in the report_
  - [x] 2.2 One submission online, found by the other key's answer, and the next scheduled run; by counts.
    - _Requirements: R1.1, R2.5_
    - _Test: **AT-9**, in the report_
  - [ ] 2.3 **Owner:** sign the spec off.
    - _Requirements: all_
    - _Test: the report_
