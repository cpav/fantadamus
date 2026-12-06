# Requirements Document: `mvp-gate` (Phase 3, first spec)

Status: **Approved by the owner, 2026-12-06**, with both recommendations · Workflow: requirements-first · Depends on: Phase 2 (signed off 2026-11-24)
and `mvp-scoreline` (signed off 2026-12-04) · Abbreviation: `gt` · Research: GitHub's record of the last ten pull-request
runs, the suite timed test by test on the owner's Mac, `make mutate` tried on pytest 9.2.0 and 9.1.1, and PyPI's release
records of `mutmut`, libcst and pytest, all on 2026-12-06 (counts and times only)

## Introduction

Phase 3 puts Fantadamus online. It starts with the gate (the owner's decision of 2026-11-24, the [Phase 2
report](../../../docs/reports/phase-2-report.md)'s decision 1): the [review before Phase
3](../../../docs/reports/review-before-phase-3.md)'s two gate changes, its cheaper through-the-tools tests (R8) and the
mutation set's two gaps, before Phase 3 adds tests of its own. Since then `make mutate` has stopped working, and CI has
reached its budget. This spec does all of that, and changes no answer, number or schedule.

What the gate looks like today:

- **CI is at its budget.** The last ten pull-request runs, from 1 to 4 December, took 223 to 404 seconds from start to
  finish. Their median is 296.5 s against the 300 s budget (`quality.md`), five went over it, and the two latest took
  397 and 404 s. `mvp-scoreline`'s report counted a median of 327 s. In the 404-second run the tests were 370 s of
  `make check`'s 386 s: 1,827 passed and 10 skipped, under the coverage tracer, on four workers.
- **The inner loop is near twice its budget.** `make test-fast` took 34, 36 and 43 s in three runs on the owner's Mac,
  against the 20 s `quality.md` sets; it was 34 s at the end of Phase 2.
- **Where the time goes,** summed over every test of one run on the owner's Mac, with the gate's profile and coverage
  on, as `make check` runs them:

  | Layer | Tests | Summed time | Share |
  |---|---:|---:|---:|
  | Acceptance | 455 | 612 s | 41% |
  | Property | 123 | 487 s | 33% |
  | Integration | 272 | 382 s | 25% |
  | Unit | 874 | 17 s | 1% |
  | Contract | 113 | 1 s | 0% |
  | **All** | **1,837**, 10 of them skipped | **1,498 s**, 434 s from start to finish on four workers | |

  - 371 tests take a second or more, and they are 94% of the time. The 367 tests in files that ask their questions
    through the in-process MCP client take 813 s, 54%.
  - 19 property tests in 11 files reach the disk, the lake or the tools: 143 s at 500 examples each. They are also 38 of
    the 63 seconds `make test-fast` sums. The other 104 property tests are pure and take 336 s.
  - Phase 0's tests of ruff and mypy take 7 s. `sqlfluff` runs among the quick checks, side by side with the others,
    and finds no `.sql` file to read.
- **`make mutate` stops before its first mutant.** pytest 9.2.0, taken with the week's updates in #177, keeps a test's
  id as `nodeid` and no longer as `_nodeid`. `mutmut` 3.7.0 reads `item._nodeid` while it collects its stats, so every
  run ends with "failed to collect stats" and exit code 1. Every `mutmut` that reads `nodeid` (3.8.0 to 3.10.0, the
  latest, of 2 December) needs libcst 1.9 or later, and libcst 1.9.0, its latest, publishes no macOS x86_64 wheel for
  Python 3.12, so it doesn't install on the owner's Intel Mac. Tried here, on the same lockfile with pytest held at
  9.1.1: `mutmut` 3.7.0 ran the odds module's 168 mutants to the end in 80 s and caught 164. The set has grown to 6,370
  mutants, from 5,603 at Phase 2's run, which finished in 8 of its 10 minutes.
- **The mutation set's two gaps** (the Phase 2 report): two pure test files that, with `mvp-fixes` AT-7, catch 8 of its
  survivors aren't in its selection, and no fast test checks that the advice behind an override keeps the answer's chances of starting. An
  alert's "why" quotes them, though they never decide whether it alerts (`mvp-alerts` R2.3).

The owner approved both gate changes on 2026-11-24, as the review recommended:

1. property tests that reach the disk or the tools run 100 examples in the pull-request gate and 500 at phase gates (the
   review's R9);
2. `sqlfluff` leaves, since the repository has no `.sql` file, and Phase 0's two tests of ruff and mypy leave the
   pull-request gate for phase gates (the review's R12).

Neither removes a check of the product. R8 removes none either: a test that goes through the tools starts from a copy
of a round already collected, instead of collecting it again. The review measured 0.47 s of set-up and 0.44 s for a
first question, which collects the pages, against 0.14 to 0.20 s for any later question; copying a finished lake took
0.02 s. Its third step, one process for the budget tests, came with `mvp-store` (design C7), and its second, tests that
call the application rather than the protocol, waits for the application to leave `mcp/` (the review's R4).

**Not in this spec:**

- the review's R3 to R7, one application with thin adapters, one registry of facts and pages, one way to gather and to
  price: they come next in Phase 3 (the owner's decision of 2026-11-16, the review's decision 1), before the endpoint,
  which takes its user with each request and its files from one place;
- R8's second step, after R4; and R10, R11, R13, R15 and R16, later in Phase 3;
- splitting CI's tests across jobs, or a larger runner: the first makes CI run something other than `make check`, the
  second costs money. If this spec misses its target, its report proposes the next step as a decision (R6.4);
- a Python newer than 3.12, which coverage's faster core would need: a question for the endpoint's platform;
- the remote MCP endpoint, ADR-0002 and ADR-0003, the bootstrap with its budget alarm, and the deploy gate: Phase 3's
  next specs. Nothing in this spec reaches AWS, and no paid service is added;
- any change to a chance, a value, a constant, an answer, an alert or the schedule. The owner's checkout, which the
  schedule runs, is untouched until a pull request is merged and pulled.

## Glossary

| Term | Meaning |
|---|---|
| Pull-request gate | `make check`, the same locally and in CI (`quality.md`); its time is CI's, from a run's start to its finish |
| Thorough run | The set this spec moves out of the pull-request gate, run in full: every property test with 500 examples, and Phase 0's tests of ruff and mypy. Run at each phase gate (and weekly in CI, decision 2) |
| Disk-bound property test | A Hypothesis test that reaches the disk, the lake or the tools, in whichever layer it is; and any test under `tests/property` that does. *Amended with the design (2026-12-06, for the owner's approval): it said "a test under `tests/property`", which left out three Hypothesis tests in `integration/store`* |
| Pure property test | Any other property test: it calls functions with no I/O |
| Through-the-tools test | A test that asks a question through an in-process MCP client, on a lake the test builds |
| Finished lake | A harness's round once its first question has collected and stored it: the lake, the collection log, the robots cache and the decision log as that question leaves them |
| Mutation set | `make mutate`'s modules (`only_mutate`) and the fast tests it runs against them (its selection) |
| Survivor | A mutant that no test in the selection catches |

## Requirements

### Requirement 1: `make mutate` runs again

**User Story:** As the owner, I want the mutation run to work on my Mac, so that a phase gate, and a task on its own
code, can break the code on purpose again.

- **R1.1** THE SYSTEM SHALL run `make mutate` to the end on the owner's Intel Mac from the locked environment, with no
  package built from source.
- **R1.2** It SHALL do so by holding pytest below 9.2 for the mutation run: no `mutmut` that reads `nodeid` installs on
  the owner's Mac. The lockfile holds one version of each package for every group, so the design says whether the hold
  covers the whole suite or the mutation run alone.
- **R1.3** Dependabot SHALL NOT propose pytest 9.2 or later while the hold lasts, with the reason beside the rule, as it
  already skips libcst 1.9 and `mutmut` 3.8. The reason SHALL name what lifts the hold: a `mutmut` that reads `nodeid`
  and installs on the Intel Mac.
- **R1.4** A run that can't collect its stats or can't start SHALL end with a non-zero exit code, as it does today.
- **R1.5** THE whole mutation set SHALL finish within `make mutate`'s 10-minute limit on the owner's Mac. If it doesn't,
  the design splits it into named parts that each do, and a phase gate runs every part.

### Requirement 2: The mutation set's two gaps, and one full run

**User Story:** As the owner, I want the mutation run to see what the fast tests already catch, and a test for what
none catches, so that its score means what it says.

- **R2.1** THE mutation set's selection SHALL include `tests/property/fixes/test_record.py` and
  `tests/unit/fixes/test_review_log.py`. Both are pure, the second writing only a log in a temporary folder. With
  `mvp-fixes` AT-7 they catch 8 of Phase 2's survivors in the review's code; any of the 8 they don't catch SHALL be
  named with the test that does.
- **R2.2** A fast test in the selection SHALL check that the advice behind an override carries the answer's chances of
  starting (`last_advice`, the override's branch), so that dropping or emptying them fails it.
- **R2.3** Once R1 to R2.2 hold, one full run SHALL read every survivor in code changed since Phase 2's run of
  2026-11-24 (`mvp-cameos`, `mvp-next-round` and `mvp-scoreline`): each is caught by a new test, or recorded as
  equivalent or harmless, with why.
- **R2.4** The spec's report SHALL give the share caught beside Phase 2's 97.7% (5,316 of the 5,441 mutants the fast
  tests reach).

### Requirement 3: Property tests that reach the disk run 100 examples in the gate

**User Story:** As the owner, I want the gate's slowest property tests to run fewer examples on each pull request and
all of them at a phase gate, as I approved on 2026-11-24, so that the gate keeps its time without losing a check.

- **R3.1** Every disk-bound property test SHALL either be restated as a property of a pure function, where what it
  states is about one (the review found the as-of reads and "context moves nothing" to be), or be marked as
  disk-bound, or, where it runs no Hypothesis examples, move to the integration layer, where it runs as today.
  *Amended with the design (2026-12-06, for the owner's approval): the last option added, for three tests that run
  once and that fewer examples can't speed.*
- **R3.2** THE pull-request gate SHALL run each marked test with 100 examples, and every other property test with
  `hypothesis_ci_examples`, 500, as today.
- **R3.3** The thorough run SHALL run every property test with 500 examples.
- **R3.4** A property test that reaches the disk, the lake or the tools without the mark SHALL fail, so that a new one
  can't slip unnoticed into the fast loop or into the 500-example set.
- **R3.5** `make test-fast` SHALL run no test that reaches the disk or the tools, and SHALL take under 20 seconds on the
  owner's Mac (`quality.md`).
- **R3.6** `hypothesis_ci_examples` SHALL stay at 500 with its direction. The marked tests' count SHALL be a threshold of
  its own in `config/thresholds.toml`, at 100, that may only rise.

### Requirement 4: What tests the tools leaves the pull-request gate

**User Story:** As the owner, I want the gate to stop checking tools that have nothing to check, or that Phase 0
already proved, so that its time goes on the product.

- **R4.1** `sqlfluff` SHALL leave: its check in `make check`, its configuration, its pre-commit hook and its dependency.
- **R4.2** A test SHALL fail when a `.sql` file is committed while `sqlfluff` is gone, so that `engineering-foundation`
  R4.3, which lints SQL files where they exist, still holds.
- **R4.3** `test_at1_format_lint_gate` and `test_at2_type_gate`, Phase 0's proof that ruff and mypy block a bad file,
  SHALL leave the pull-request gate and run, unchanged, in the thorough run.

### Requirement 5: A through-the-tools test pays for its question

**User Story:** As the owner, I want a test that goes through the tools to cost its question and not the building of
its round, so that the gate's time follows what it tests (the review's R8).

- **R5.1** THE test suite SHALL build each harness's finished lake once per worker, and each through-the-tools test that
  starts from that round SHALL start from its own copy of it.
- **R5.2** What every through-the-tools test sets up alike, and that no test changes, SHALL be done once per worker too,
  where it is measured to pay: the review found most of a test's set-up in registering the tools, whose schemas are
  generated again for every test, and in the client checking each tool's output schema on its first call.
- **R5.3** A test SHALL see what it sees today: its own files, nothing another test wrote, its own clock, and the same
  facts, pages and answers.
- **R5.4** No test's assertions SHALL change, and no test SHALL be skipped, deleted or made weaker to save time. The
  report SHALL list every test that changed and why.

### Requirement 6: The gate inside its budgets, with room for Phase 3

**User Story:** As the owner, I want the gate back under its budget with room to spare, so that Phase 3's own tests
don't push it over again.

- **R6.1** THE pull-request gate's median SHALL be under 4 minutes, measured over ten CI runs of the spec's last commit
  (decision 1). `ci_time_budget_minutes` stays at 5.
- **R6.2** No check of the product SHALL leave the pull-request gate, and no threshold SHALL move except as R3.6 says.
  Coverage's floor stays at 90% of lines and of branches.
- **R6.3** The spec's report SHALL give, before and after: CI's median, `make check` and `make test-fast` on the owner's
  Mac, and the summed time per layer.
- **R6.4** IF R6.1 isn't met THEN the report SHALL say by how much and where the time goes, and propose the next step as
  a decision for the owner. This spec SHALL NOT split CI into several jobs or pay for a larger runner.

### Requirement 7: Proof, order and docs

- **R7.1** Each requirement SHALL come with its test written first and seen failing (`quality.md`). The spec SHALL add no
  dependency, service or account.
- **R7.2** `make mutate` SHALL be fixed first (R1), so that the later tasks can break their own changes on purpose.
- **R7.3** THE SYSTEM SHALL update `quality.md` (the two gate changes with the owner's approval date, the thorough run,
  the new threshold, the check table without `sqlfluff`), ADR-0001 (a dated note: `sqlfluff` retired until a `.sql`
  file exists; pytest held below 9.2), `.github/dependabot.yml`, the README's status and `product.md`.
- **R7.4** No pull request of this spec SHALL change a rule by which a number, an answer or an alert is worked out.

## Acceptance tests

| Test | Proves | Requirement |
|---|---|---|
| AT-1 | On the owner's Intel Mac, from the lockfile: the mutation group installs from wheels alone, and `make mutate` on one module runs to the end and reports what it caught; a run whose stats fail exits non-zero; Dependabot skips pytest 9.2 and later, with the reason | R1.1 to R1.4 |
| AT-2 | The whole mutation set runs within its limit, or in named parts that each do; every survivor in code changed since 2026-11-24 is caught or recorded with why; the share caught is given beside 97.7% | R1.5, R2.3, R2.4 |
| AT-3 | The two pure files are in the selection, and each of the 8 mutants is caught there or named with the test that catches it; with the chances dropped from an override's advice, a fast test fails | R2.1, R2.2 |
| AT-4 | Every property test that reaches the disk or the tools is restated as pure, marked, or, if it runs no examples, moved to the integration layer; an unmarked one that opens a lake or a client fails; in `make check` the marked tests run 100 examples and the others 500; the thorough run runs every one with 500 | R3.1 to R3.4 |
| AT-5 | `make test-fast` runs no marked test and takes under 20 s on the owner's Mac, the median of three runs | R3.5 |
| AT-6 | The ratchet refuses `hypothesis_ci_examples` below 500 and the new threshold below 100 | R3.6, R6.2 |
| AT-7 | No `sqlfluff` check, configuration, hook or dependency is left; a committed `.sql` file fails a test; Phase 0's two tests run in the thorough run, not in `make check`, and each still fails on a bad file | R4 |
| AT-8 | A through-the-tools test starts from its own copy of a finished lake built once per worker, and from set-up shared where R5.2 measured it to pay: what one test writes, another doesn't see; the suite has as many tests as before, less the two moved, and none skipped that ran; the set-up's time per test, before and after | R5 |
| AT-9 | Ten CI runs of the spec's last commit: the median is under 4 minutes; the report gives every number R6.3 asks for | R6.1, R6.3 |
| AT-10 | No new dependency; nothing under `src/` changes, or, where R3.1 needs a pure function brought out, every answer on a copy of the owner's lake is identical before and after; the docs updated | R6.2, R7 |

## Review (Analyze-Requirements style)

- **Ambiguity:** "reaches the disk" means opening a file, a lake or an MCP client, or starting a process; a temporary
  folder counts. The 4 minutes are wall clock from a run's start to its finish, as `quality.md` counts the budget. "The
  spec's last commit" is the head of its last pull request, run ten times.
- **Conflict:** `quality.md` lets Hypothesis's example count move only up. R3.2 runs fewer examples for the marked tests
  in the pull-request gate; the owner approved that on 2026-11-24, `hypothesis_ci_examples` itself doesn't move (R3.6),
  and every property still runs 500 examples in the thorough run (R3.3). `quality.md` is amended to say so (R7.3).
  `engineering-foundation` R4.3 holds through R4.2. Its AT-1 and AT-2 keep running, at phase gates; Phase 0 was signed
  off on 2026-10-26. "`make check` is the same locally and in CI" holds: nothing here makes CI run anything else.
- **Testability:** every requirement has a test. AT-1, AT-5 and AT-9's local numbers need the owner's Intel Mac, which
  the agent runs on; nothing needs the owner's hands.
- **Dependencies:** the review's R8, R9 and R12, and its finding 5; `mvp-store`'s timing process (design C7);
  `mvp-alerts` R2.3; `mvp-fixes` (the review log); #177, which brought pytest 9.2.0.

## Decisions taken here

Small ones, made by the agent and logged as `structure.md` asks:

- **Hold pytest, don't move `mutmut`.** The brief allowed either; only the hold installs on the Intel Mac (above).
- **R8 is two steps here, not three:** its third came with `mvp-store`, and its second waits for R4.
- **The spec is `mvp-gate`, abbreviation `gt`:** Phase 3 is still the MVP, and the abbreviation joins `structure.md`'s
  list.

## Decisions for the owner

Both decided by the owner on 2026-12-06, as recommended ("Approve both").

1. **Aim for a median under 4 minutes, not just under 5?**
   - **Recommendation:** yes, for this spec, with the budget itself left at 5 minutes. The slices of Phase 2 added 20 to
     40 seconds of tests each, and Phase 3 will add its own: the infrastructure's checks, the endpoint's tests and the
     smoke test. A gate that ends this spec at 4¾ minutes would be over again within a slice or two.
   - **How close it is:** from today's times, the disk-bound properties at 100 examples save about 110 of the suite's
     1,498 summed seconds, Phase 0's two tests 7, and a finished lake copied in place of a first collection, at the
     review's 0.5 to 0.7 s a test, 180 to 260. That is a fifth to a quarter of the tests' time, and would put today's
     median near 4 minutes. Under it is likely, not certain: R5.2 is there for the rest, and R6.4 if that isn't enough.
   - **The alternative** is to stop once the median is under 5 minutes, which is less work in this spec and more in the
     next.
2. **Also run the thorough set weekly in CI?**
   - **Recommendation:** yes: on Mondays beside the dependency audit, and at each phase gate. You approved 500 examples at
     phase gates, which may be weeks apart; a weekly run finds a rare failure within a week, e-mails you as the audit
     does, and costs nothing on a public repository. It adds a job to the weekly workflow and nothing to a pull request.
   - **The alternative** is phase gates only, as approved on 2026-11-24.

## Next

Once these requirements are approved: the design and the tasks, each for your approval. After this spec, Phase 3
continues with the review's R3 to R7, then the endpoint: ADR-0002 and ADR-0003, the bootstrap with the budget alarm, the
deploy gate and the remote MCP endpoint. Its first question, whether the approved sites answer requests from AWS
addresses, needs a deploy, so it waits for your approval.
