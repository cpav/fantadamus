# Spec report: `mvp-split-ci`

2026-12-13 · Phase 3, second spec · **For the owner's sign-off** (task 4.4)

CI now runs `make check` in parts, as parallel jobs. The quick checks and the audit run in one job, the two halves of
the tests in two more at the same time, and a last job, `check`, adds up the coverage and passes only if every other
job passed. RESULT_SENTENCE Nothing under `src/` changed: no answer, number or schedule moved. `make check` on the
owner's Mac is still one command.

## What the spec delivered

- **`pytest --shard i/2`** keeps half the test files. They are shared out longest first by their times in
  `tests/shard_times.json`, which `make shard-times` writes from a run timed as `make check` times it. The eight files
  with budget tests stay in one half, so their timing process starts only there. A new test file lands in a half by
  itself. The number of halves, `SHARDS`, is set once.
- **Coverage in parts.** Each run of the tests writes its own coverage file, and the coverage check adds up the parts
  it is told before gating on the same floors, 90% of lines and of branches. A missing part fails the check, by name.
- **Make targets for CI's jobs:** `make check-quick`, `make check-shard SHARD=<i>` and `make check-coverage`. Together
  they run exactly what `make check` runs.
- **Four jobs in CI:** `static`, `tests (1)`, `tests (2)` and `check`, with `pr` unchanged. `check` and `pr` are still
  the required checks, so the ruleset didn't change.
- **The runner named:** every run that tests prints its processor and cores first.

## The gate, before and after

| | Before (`mvp-gate`'s last commit) | After (this spec's last commit) |
|---|---:|---:|
| CI, ten runs: median | 328 s | AFTER_MEDIAN |
| CI, ten runs: range | 174 to 351 s | AFTER_RANGE |
| `make check` on the owner's Mac | 365 s (task 1's branch) | 337 s (task 2's branch) |

TEN_RUNS_TABLE

## Where CI's time goes now

WHERE_TIME_GOES

## Found on the way

- **`mvp-gate`'s property guard stopped `os.fdopen`** of a file it had already let through by its path. That is how
  Hypothesis writes its constants cache under `.hypothesis/`. It only showed when a module was first imported in the
  middle of a run, which the halves would have made likelier. The guard now lets an open by descriptor through, with a
  test (task 1).
- **The coverage check is still run with no arguments** by Phase 0's entry-point test, so without `--parts` it gates
  on `coverage.json` as before (task 2).
- **`make shard-times` leaves out the balance test,** which checks the very list the run writes (task 1).
- **One budget test is sensitive to a busy Mac:** `test_at12_a_squad_with_rules_stays_in_budget` measured 3.03 CPU
  seconds against its 3.0 while other tests ran on the same machine, and 1.4 s alone. Nothing here changed it; it is
  noted because the halves on one Mac, one after the other, would see it too.

## Faults by hand

Each task broke its own code once; every fault failed a test.

| Fault | Caught by |
|---|---|
| `assign` to the fullest half | `test_assign_shares_out_longest_first` |
| The budget files not grouped | `test_the_budget_files_are_one_unit` |
| The other half's tests kept | `test_at1_the_halves_are_disjoint_and_whole` |
| Any number of halves accepted | `test_a_wrong_shard_says_why[1/3]` |
| The budget files not recorded | `test_the_record_times_each_file_and_names_the_budget_files` |
| Descriptor opens stopped again | `test_p2_an_open_file_descriptor_is_never_stopped` |
| A missing part not named | `test_at3_a_missing_part_is_named` |
| Only the first part added up | `test_at3_two_parts_add_up` |
| No coverage file per part | `test_at4_the_parts_are_exactly_make_check` |
| A check's own environment dropped | `test_a_checks_own_environment_reaches_its_command` |
| The runner not named | `test_the_runner_is_named_before_a_run_that_tests` |
| Every part running half 1 | `test_at4_the_parts_are_exactly_make_check` |
| `check` without `!cancelled()` | `test_at4_the_jobs_and_their_needs` |
| A skipped or cancelled job counted as passed | `test_p3_the_results_step_passes_only_when_all_succeed` |
| One half only | `test_at4_the_matrix_is_the_halves` |
| The hidden coverage file not uploaded | `test_at4_the_coverage_parts_travel` |
| `fail-fast: true` | `test_at4_the_matrix_is_the_halves` |
| `check` not waiting for `static` | `test_at4_the_jobs_and_their_needs` |

## Acceptance tests

| Test | Result |
|---|---|
| AT-1 | Passes on a small tree through `pytester`. On the real suite, 1,932 tests collected whole, 799 and 1,133 in the halves, none in both, all eight budget files in one half |
| AT-2 | The committed times balance: 713.5 s in each half, from 367 files and 1,427 s summed |
| AT-3 | The coverage check adds up two parts, names a missing one, fails below a floor. On the Mac, the halves' coverage added up to `make check`'s own totals: lines 98.7%, branches 95.9% |
| AT-4 | The workflow's tests pass, against 23 failures on the old workflow. On GitHub, [run 49086594832](https://github.com/cpav/fantadamus/actions/runs/49086594832) (#210, closed unmerged): only `tests (2)` failed, and `check` failed with "no coverage from shard-2: did its tests run?" and "the gate's tests job ended in failure" |
| AT-5 | `make check` on the Mac: 365 s before, 337 s after, one line per check |
| AT-6 | AT6_RESULT |
| AT-7 | Nothing under `src/` changed, the 18 checks and the thresholds are as they were, no package was added, and the docs name the parts (`tests/acceptance/split/test_at7_docs.py`) |

## Decisions taken in the spec

- **The plugin times the files itself** (`--record-shard-times`) instead of reading a JUnit record. No XML is parsed,
  and the budget files come from the same collection (design C2, amended in task 1).
- **`check` adds up the coverage before it reads the other jobs' results.** A half that failed uploads nothing, so the
  coverage check names it, and the results step still runs after it.
- **`quality.md` changed with the workflow** in task 3, rather than in task 4.
- THREE_HALVES_DECISION

## Cost

Nothing. Standard runners are free on a public repository. A run uses one to two runner-minutes more than before, for
the extra set-up and collection, and the two coverage files are kept for a day. Nothing reached AWS.

## Open risks

- **The halves drift** as tests are added. Each run shows both halves' times, and `make shard-times` at each spec's end
  rebalances them.
- **pytest is still held at 9.1.1** for `mutmut` (from `mvp-gate`), and the cryptography allowlist entries expire on
  2027-01-26.
- **Three Dependabot pull requests wait for the owner** (#194 to #196).

## Decisions for the owner

1. **Sign the spec off?** OWNER_DECISION_1

## Next

Phase 3 continues with the review's R3 to R7, one application with thin adapters, before the remote endpoint and its
ADRs (ADR-0002, ADR-0003), the bootstrap with the budget alarm, and the deploy gate.
