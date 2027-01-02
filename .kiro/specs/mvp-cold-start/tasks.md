# Implementation Plan: `mvp-cold-start` (between Phase 3 and v1)

Status: **Covered by the owner's approval of 2027-01-01** (requirements, decision 3) · From the approved
[requirements](requirements.md) and the [design](design.md)

## How to read and run these tasks

- **One top-level task = one branch = one pull request**, named `<type>/cl-<n>-<slug>`. Each sub-task's test is
  written first and seen failing (red → green).
- **Before a task**, run `make task-check TASK=<n> SPEC=mvp-cold-start`.
- **Work in a worktree, never in `~/Documents/fantadamus`.**
- The endpoint's part, R1 and R2, was `mvp-online` task 13.

## Tasks

- [x] 1. The collector fetches a record only when it needs it
  - Branch: `feat/cl-1-records-when-needed` · Depends on: none · ADRs: none
  - [x] 1.1 The store opens records one way, and that way fetches them.
    - _Requirements: R3.1, R3.3, R3.5_
    - _Test: **AT-6** `tests/integration/cold_start/test_records_when_needed.py`_
  - [x] 1.2 A table is written from every record or not at all.
    - _Requirements: R3.2_
    - _Test: `tests/integration/cold_start/test_all_or_nothing.py`_
  - [x] 1.3 Publishing only adds records, whatever state the copy is in, and either version of the code follows the other.
    - _Requirements: R2.3, R3.4_
    - _Test: `tests/integration/cold_start/test_bronze_only_grows.py`_
  - [x] 1.4 The same lake as a collector that copies everything.
    - _Requirements: R3.2, R3.3, R3.4, R4.1_
    - _Test: **AT-5** (P1, P2) `tests/property/cold_start/test_same_lake.py`_
  - [x] 1.5 The times and the requests measured, the answers on a fresh copy of the home compared, the docs.
    - _Requirements: R4.2, R4.3, R4.5_
    - _Test: **AT-7** the answers tool and `tests/infra/test_plan_snapshot.py`; **AT-9**
      `tests/acceptance/cold_start/test_docs.py`; the times, in the design_

- [x] 2. The deploy and the online check
  - Branch: none of its own · Depends on: 1 · ADRs: none
  - [x] 2.1 The deploy, its plan shown and approved as the owner arranged it; the smoke test passes.
    - _Requirements: R4.4_
    - _Test: the deploy's plan line and the smoke test, in the report_
  - [x] 2.2 The collector's run time and S3's record count, from the logs.
    - _Requirements: R3.1, R3.4_
    - _Test: **AT-8**, in the report_
    - Both are in the [report](../../../docs/reports/spec-mvp-cold-start.md). Signed off by the owner on 2027-01-02, with
      AT-8's last part still to be seen: an answer for the second player.
