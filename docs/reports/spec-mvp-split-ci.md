# Spec report: `mvp-split-ci`

2026-12-13 · Phase 3, second spec · **Signed off by the owner on 2026-12-13** (task 4.4)

CI now runs `make check` in parts, as parallel jobs. The quick checks and the audit run in one job, the two halves of
the tests in two more at the same time, and a last job, `check`, adds up the coverage and passes only if every other
job passed. Over ten runs of the spec's last commit, the gate's median is 185 s, from 328 s, and the slowest run took 208 s: the 4-minute target is met with two halves, on whichever runners a run gets. Nothing under `src/` changed: no answer, number or schedule moved. `make check` on the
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
| CI, ten runs: median | 328 s | **185 s** |
| CI, ten runs: range | 174 to 351 s | 149 to 208 s |
| `make check` on the owner's Mac | 365 s (task 1's branch) | 337 s (task 2's branch) |

The ten runs, one after another, of [run 49087162664](https://github.com/cpav/fantadamus/actions/runs/49087162664)
(#211's head), from each run's start to the end of its last job. All ten passed.

| Run | Wall | `tests (1)` | `tests (2)` | `static` | `check` | Half 1's runner | Half 2's runner |
|---:|---:|---:|---:|---:|---:|---|---|
| 1 | 149 s | 136 s | 99 s | 29 s | 9 s | EPYC 9V74 | EPYC 9V45 |
| 2 | 183 s | 130 s | 168 s | 24 s | 10 s | Xeon 6975P-C | EPYC 7763 |
| 3 | 187 s | 115 s | 169 s | 29 s | 12 s | EPYC 9V45 | EPYC 7763 |
| 4 | 164 s | 141 s | 118 s | 21 s | 17 s | EPYC 9V74 | Xeon 6975P-C |
| 5 | 152 s | 134 s | 104 s | 23 s | 12 s | Xeon 6975P-C | EPYC 9V45 |
| 6 | 207 s | 184 s | 171 s | 27 s | 17 s | EPYC 7763 | EPYC 7763 |
| 7 | 194 s | 168 s | 166 s | 26 s | 20 s | Xeon Platinum 8573C | EPYC 7763 |
| 8 | 208 s | 186 s | 156 s | 26 s | 16 s | EPYC 7763 | Xeon Platinum 8573C |
| 9 | 197 s | 169 s | 179 s | 28 s | 12 s | Xeon Platinum 8573C | EPYC 7763 |
| 10 | 152 s | 132 s | 130 s | 25 s | 14 s | Xeon 6973P-C | Xeon 6975P-C |

Each half's time includes its set-up (about 16 s) and the collection of the whole suite. `pr` took 9 to 15 s.

## Where CI's time goes now

- **The slower half decides the run.** A run takes the slower half's time, then `check`'s 9 to 20 s, and a few seconds
  between jobs. `static` and `pr`, at under 30 s, never wait on anything.
- **The runners' processors now have names.** `mvp-gate` saw a fast kind and a slow kind of runner; the runner's line
  shows which is which:

  | Processor | Halves | Time per half |
  |---|---:|---:|
  | AMD EPYC 9V45 | 3 | 99 to 115 s |
  | Intel Xeon 6975P-C, 6973P-C | 5 | 118 to 134 s |
  | AMD EPYC 9V74 | 2 | 136 to 141 s |
  | Intel Xeon Platinum 8573C | 3 | 156 to 169 s |
  | AMD EPYC 7763 | 7 | 166 to 186 s |

  Ten of the twenty halves got one of the two slower kinds, and six of the ten runs had at least one. On a slow runner,
  a half now takes about what the whole suite's tests took on a fast runner before (151 s).
- **The halves stay even.** On the same kind of runner they were within 10% of each other: 184 and 171 s on two EPYC
  7763s, 132 and 130 s on two Xeon 6900s. The first half carries the budget tests' timing process.
- **What a third half would buy:** about a minute on the slow runners, at the price of another set-up and collection
  per run. It isn't needed for the target (R3.3), and Phase 3's own checks can join as jobs of their own.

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
| AT-6 | Ten runs of the last commit: median 185 s, all under 3½ minutes, none failed; each half named its runner's processor and cores |
| AT-7 | Nothing under `src/` changed, the 18 checks and the thresholds are as they were, no package was added, and the docs name the parts (`tests/acceptance/split/test_at7_docs.py`) |

## Decisions taken in the spec

- **The plugin times the files itself** (`--record-shard-times`) instead of reading a JUnit record. No XML is parsed,
  and the budget files come from the same collection (design C2, amended in task 1).
- **`check` adds up the coverage before it reads the other jobs' results.** A half that failed uploads nothing, so the
  coverage check names it, and the results step still runs after it.
- **`quality.md` changed with the workflow** in task 3, rather than in task 4.
- **Two halves were enough** (R3.3): the median is under 4 minutes, so three weren't tried.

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

1. **Sign the spec off?** Signed off on 2026-12-13 ("Sign off, go on"). Every acceptance test passes, the median is 185 s against the 4-minute target and the
   5-minute budget (kept, as you decided), and nothing under `src/` changed. Your checkout in `~/Documents/fantadamus`
   is on `main` as of 4 December; a `git pull` there brings both gate specs, and changes no answer.

## Next

Phase 3 continues with the review's R3 to R7, one application with thin adapters, before the remote endpoint and its
ADRs (ADR-0002, ADR-0003), the bootstrap with the budget alarm, and the deploy gate.
