# Requirements Document: `mvp-split-ci` (Phase 3, second spec)

Status: **Approved by the owner, 2026-12-13**, with the recommendation · Workflow: requirements-first · Depends on: `mvp-gate` (signed off
2026-12-13) · Abbreviation: `sc` · Research: GitHub's job records of the ten runs of #203's head and of `main`'s latest
run, and the suite's time per test file from one run on the owner's Mac, all on 2026-12-12 and 2026-12-13 (counts and
times only)

## Introduction

`mvp-gate` made the test suite 26% faster on the owner's Mac, but CI's median over ten runs of its last commit stayed at
328 s, above the 4 minutes it aimed for and the 5-minute budget (`quality.md`). The time depends on the runner GitHub
hands out: the same commit's tests took 151 s on one and 315 s on another, and seven of the ten runs got the slower
kind. On 2026-12-13 the owner chose the report's recommendation (its decision 3): split the tests across two CI jobs that
run at the same time, before Phase 3 adds tests of its own. This spec does that, and changes no answer, number or
schedule.

What CI looks like today:

- **One job runs `make check`.** In `main`'s latest run (2026-12-12), the job took 221 s: 16 s to set
  up, then `make check` 200 s, of which the tests were 189 s (1,889 passed, 10 skipped, on four workers) and the quick
  checks about 10 s. A second job, `pr`, checks the title and the commits on pull requests. The ruleset on `main`
  requires `check` and `pr`.
- **The tests are nearly all of it,** and they split evenly by file. In the last run of `mvp-gate` on the owner's Mac,
  the 363 test files summed 1,163 s. Shared out by their times, two halves come to 582 s each, and three thirds to
  388 s each. The longest file, the alerts' budget tests, takes 74 s.
- **What two jobs should give:** each half's tests take about 75 s on a fast runner and about 160 s on a slow one. With
  each job's 16 s of set-up, and 20 to 30 s for a last job that adds up the coverage, a run should take about 2 to 3½
  minutes, whichever runners it gets.
- **Some work is paid once per run.** The budget tests, in eight files, share one timing process that starts as the run
  begins and takes about a minute of the machine (`mvp-store` design C7). Two jobs that both had budget tests would
  both pay for it.
- **Coverage is measured on the whole suite.** `make check` gates on 90% of lines and of branches in `src/` and
  `scripts/`. A test in one half may be the only one covering a line that the other half's code also runs, so neither
  half's coverage alone means anything: the halves' data must be added up before the gate reads it.

`engineering-foundation` R1.2 already allows this: CI runs `make check` "either as one job or as parallel jobs whose
`make` sub-targets together are exactly `make check`, with no CI-only variant of any check it contains", and its R12.1
names the split. The spec report expected R1.2 to need amending; it doesn't, as long as the jobs' targets together run
exactly what `make check` runs.

**Not in this spec:**

- a larger runner, which costs money, or coverage's faster core, which needs Python 3.14 (the report's alternatives);
- splitting `make check` on the owner's Mac, which keeps running everything in one command;
- the weekly thorough run, which takes 1½ minutes in one job;
- the review's R3 to R7, which come next in Phase 3, and everything that reaches AWS. Nothing in this spec reaches AWS,
  and no paid service is added;
- any change to a chance, a value, a constant, an answer, an alert or the schedule. Nothing under `src/` changes.

## Glossary

| Term | Meaning |
|---|---|
| Pull-request gate | Every check a pull request must pass: `make check`, and `pr`'s title and commit checks. Its time is wall clock, from a workflow run's start to the end of its last job (`quality.md`) |
| Shard | One of the parts the test suite is split into, by file; each runs in a CI job of its own |
| Split | Which test files go to which shard, and how many shards there are |
| Fast and slow runners | The two kinds of `ubuntu-latest` runner seen in `mvp-gate`'s ten runs, one taking about twice as long as the other on the same tests |

## Requirements

### Requirement 1: The tests in two jobs at once

**User Story:** As the owner, I want CI's tests to run in two halves at the same time, so that a pull request takes
about half as long whichever runners it gets.

- **R1.1** WHEN CI runs on a pull request or on `main` THE SYSTEM SHALL run the test suite in two shards, in separate
  jobs that run at the same time, each with the same command, markers, Hypothesis profile and workers as `make check`'s
  test step, on its own share of the test files.
- **R1.2** Every test that `make check` runs SHALL run in exactly one shard: none in two, none in neither. A test file
  added later SHALL land in a shard without anyone choosing one.
- **R1.3** THE split SHALL be by test file, balanced on measured times, so that the shards' summed times are within 10%
  of each other on the run the times come from. The number of shards SHALL be set in one place.
- **R1.4** Work that a run pays for once, today the budget tests' timing process, SHALL be paid in one shard only.
- **R1.5** THE split's times SHALL be refreshed with one command from a run's own record of its tests' times, and each
  CI run SHALL show each shard's time, so that a split that drifts out of balance is seen.

### Requirement 2: The same gate, in parts

**User Story:** As the owner, I want the split gate to check exactly what it checks today, and to fail as it fails
today, so that splitting it costs no protection.

- **R2.1** THE static checks and the dependency audit SHALL run in CI alongside the shards, not before them.
- **R2.2** THE coverage gate SHALL read the coverage of every shard added up, with the same floors, 90% of lines and of
  branches in `src/` and `scripts/`. IF a shard's coverage is missing THEN the gate SHALL fail and name the shard.
- **R2.3** Each CI job SHALL run a `make` target that runs the same way on the owner's Mac, with no CI-only variant of
  any check (`engineering-foundation` R1.2). Together, the jobs SHALL run exactly what `make check` runs.
- **R2.4** `make check` on the owner's Mac SHALL stay one command that runs every check and prints one pass or fail
  line per check, and SHALL take no longer than today, within 10%.
- **R2.5** THE required checks SHALL stay `check` and `pr`, so that the ruleset on `main` doesn't change. `check` SHALL
  pass only when every job of the gate passes, and SHALL fail when any of them fails, is cancelled or is skipped.
- **R2.6** No check SHALL leave the gate, no threshold SHALL move, and no test SHALL change what it asserts or be
  skipped, deleted or made weaker.

### Requirement 3: Inside the budget, measured

**User Story:** As the owner, I want the gate measured as before, and the runners named, so that I can see whether the
split did its job and why a run was slow.

- **R3.1** THE pull-request gate's median SHALL be under 4 minutes over ten CI runs of the spec's last commit, and no
  run SHALL take over 8 minutes (`quality.md`). `ci_time_budget_minutes` stays at 5 (decision 1).
- **R3.2** Each CI job that runs tests SHALL print its runner's processor model and number of cores, so that fast and
  slow runners can be told apart.
- **R3.3** IF two shards don't bring the median under 4 minutes THEN the spec SHALL measure three, which cost nothing
  on a public repository, and keep three if they do.
- **R3.4** THE spec's report SHALL give the ten runs' times and median, each job's time and runner, and `make check`'s
  time on the owner's Mac, before and after.

### Requirement 4: Proof, order and docs

- **R4.1** Each requirement SHALL come with its test written first and seen failing (`quality.md`). The spec SHALL add
  no service, account or paid plan. A GitHub action it adds SHALL be pinned to a commit, as the others are, and a Python
  package it adds SHALL have its reason in a dated note in ADR-0001.
- **R4.2** THE SYSTEM SHALL update `quality.md` (CI runs `make check`'s parts in parallel jobs; the coverage is added up
  before the gate), the GitHub setup runbook if a step changes, the README's status and `product.md`.
- **R4.3** No pull request of this spec SHALL change anything under `src/`.

## Acceptance tests

| Test | Proves | Requirement |
|---|---|---|
| AT-1 | The shards' tests, collected, are together exactly `make check`'s, with none in two; a new test file lands in one shard; every budget test is in the same shard | R1.1, R1.2, R1.4 |
| AT-2 | On the times the split comes from, the shards' sums are within 10% of each other; the number of shards is set in one place; one command refreshes the times; a CI run shows each shard's time | R1.3, R1.5 |
| AT-3 | The coverage gate on the shards' data added up passes as today; without one shard's data it fails and names the shard; below either floor it fails | R2.2 |
| AT-4 | The workflow: each job runs a `make` target; together they are exactly `make check`'s checks; the static checks and the audit don't wait for the tests; `check` fails when a shard fails, is cancelled or is skipped. Once on GitHub, a draft pull request with a test made to fail in the second shard shows `check` failed, and is then closed | R1.1, R2.1, R2.3, R2.5 |
| AT-5 | On the owner's Mac, `make check` runs every check in one command with one line each, within 10% of today's time | R2.4 |
| AT-6 | Ten CI runs of the spec's last commit: the median is under 4 minutes and none is over 8; each test job prints its runner's processor and cores; the report gives every number R3.4 asks for, and says whether three shards were needed | R3 |
| AT-7 | Nothing under `src/` changes; no check leaves the gate and no threshold moves; any action is pinned and any package noted; the docs updated | R2.6, R4 |

## Review (Analyze-Requirements style)

- **Ambiguity:** "exactly what `make check` runs" means the same checks, and the same tests with the same markers and
  profile: the halves' tests together are the whole's. "Summed time" is the time of a file's tests added up, as the
  `--junitxml` record gives it. A run's time is wall clock, from its start to the end of its last job.
- **Conflict:** `quality.md` says `make check` is "one command, the same locally and in CI". That still holds on the
  Mac; in CI, `make check`'s parts run as parallel jobs, as `engineering-foundation` R1.2 and R12.1 allow, and
  `quality.md` is amended to say so (R4.2). The spec report's note that R1.2 would need amending was wrong: it doesn't.
  `mvp-gate` R6.4 kept this spec out of `mvp-gate`, and the owner chose it on 2026-12-13.
- **Testability:** every requirement has a test. AT-4's last part and AT-6 need GitHub, and AT-5 the owner's Mac, which
  the agent runs on; nothing needs the owner's hands. AT-4's draft pull request is a throwaway, closed unmerged.
- **Dependencies:** `mvp-gate`'s report (decision 3) and its measurements; `mvp-store` design C7 (the timing process);
  `engineering-foundation` R1.2, R1.3, R8 (coverage) and R12.1; the ruleset as set in `docs/runbooks/github-setup.md`.
- **A risk:** a slow runner for one shard and a fast one for the other still leaves the run as slow as the slower half.
  R3.2 names the runners, so that the report can say how often that happens, and R3.3 is there if it's too often.

## Decisions taken here

Small ones, made by the agent and logged as `structure.md` asks:

- **The spec is `mvp-split-ci`, abbreviation `sc`,** which joins `structure.md`'s list.
- **Split by file, not by test:** a file's tests share their fixtures and set-up, and the files already split evenly.
- **`check` stays the required check's name,** as the last job of the gate, so that the ruleset doesn't change and you
  have nothing to do on GitHub.
- **Three shards only if two miss the target (R3.3):** two is what you chose; a third is free but costs another 16 s of
  set-up a run on another runner, and a little more to read in each run.

## Decisions for the owner

Decided by the owner on 2026-12-13, as recommended ("Approve, keep 5 min").

1. **Keep the 5-minute budget, rather than lower it to 4 once the median is under 4?**
   - **Recommendation:** keep 5 for now and look again at Phase 3's gate. Phase 3 will add the infrastructure's checks,
     the endpoint's tests and the smoke test; some of that can run as jobs of their own, but not all of it is measured
     yet. The budget may only go down (`quality.md`), so lowering it now could make a Phase 3 pull request ask for it
     back.
   - **The alternative** is to lower it to 4 minutes at this spec's end, if the ten runs leave room, so that the gate
     can't creep back up unnoticed.

## Next

Once these requirements are approved: the design and the tasks, each for your approval. After this spec, Phase 3
continues with the review's R3 to R7, then the endpoint: ADR-0002 and ADR-0003, the bootstrap with the budget alarm, the
deploy gate and the remote MCP endpoint.
