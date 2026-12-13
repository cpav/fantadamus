# Design Document: `mvp-split-ci` (Phase 3, second spec)

Status: **Approved by the owner, 2026-12-13** ("approve draft tasks and start them all") · From the approved [requirements](requirements.md) (2026-12-13, the
5-minute budget kept) · Research: the code on `main`, the suite's time per file from one run on the owner's Mac, the
suite collected and timed, and the coverage of two partial runs written apart and added up, all on 2026-12-13

## Overview

Nothing under `src/` changes. The spec adds a way to run part of the suite, gives each part its own coverage file, and
rewrites CI's workflow around them:

1. **`pytest --shard 1/2` runs half the suite.** The test files are shared out by their measured times, kept in a
   committed list; the files with a budget test stay together. The halves together are the whole, and none overlap.
2. **Coverage is written per part and added up by the coverage check.** `make check` on the Mac writes one part, the
   whole suite; CI writes two and adds them up in its last job. Both go through the same check.
3. **CI runs four jobs:** the quick checks and the audit, two halves of the tests at the same time, and then `check`,
   which adds up the coverage, gates on it, and passes only if every other job passed. `check` and `pr` stay the
   required checks.

## What it builds on

- **`make check`** (`scripts/checks/run_all.py`): the quick checks side by side, then the tests alone with coverage on
  four workers, then the coverage gate, then the audit. One `PASS` or `FAIL` line per check. CI's one job, `check`, runs
  it (`.github/workflows/ci.yml`); `pr` checks the title and the commits.
- **The layers and the budget tests** (`tests/conftest.py`): each test is marked by its folder, and the tests that use
  the `timings` fixture go last. The timing process starts as the run begins, but only if the run has a budget test
  (`_timings_begun` looks at `session.items`), so a run without one doesn't pay for it.
- **The coverage gate** (`scripts/checks/coverage_gate.py`): reads `coverage.json`, written by pytest-cov at the end of
  the tests, and compares lines and branches with `config/thresholds.toml`.
- **The workflow tests** (`tests/unit/test_ci_workflow.py`, `tests/unit/gate/test_weekly.py`): actions pinned by commit,
  read-only permissions, every job at most 10 minutes, no `${{ }}` inside a `run`, and `check`'s last step `make check`.

Measured on the owner's Mac (2026-12-13):

- **The 363 test files sum 1,163 s** in `mvp-gate`'s last run. Shared out longest first, two halves come to 582 s
  each; with the eight files that hold budget tests kept together (their sum is about 117 s), the halves still come to
  582 s each, to the second.
- **Collecting the suite takes about 15 s.** Each half collects all of it and runs its own share, so each pays the
  15 s; it doesn't halve.
- **Coverage written apart adds up.** Two runs of different files with pytest-cov on two workers, each with its own
  `COVERAGE_FILE`, combined into one data file and one `coverage.json` that counts both.

## Components

### C1. The split (R1.1 to R1.4)

`scripts/checks/shards.py`, pure apart from reading the list:

- **`SHARDS = 2`**, the number of halves, in this one place (R1.3). The workflow's matrix is checked against it (C5).
- **Units.** A unit is a test file, except that every file holding a test that uses `timings` belongs to one unit,
  `budget`, so the timing process starts in one half only (R1.4). A file's tests are never split.
- **Times.** `tests/shard_times.json` maps each test file to its summed seconds, to one decimal, sorted by name. A unit's
  time is the sum of its files'. A file missing from the list, a new one, counts the median of the listed files, so that
  it lands somewhere without anyone choosing (R1.2). A listed file that no longer exists is ignored.
- **`assign(units, shards)`**: longest first, ties by name, each unit to the half with the smallest sum so far, ties to
  the lower number. It returns the same split whatever order the units come in.

`tests/shard_plugin.py`, loaded by the root `conftest.py`:

- **`--shard i/n`**: in `pytest_collection_modifyitems`, the plugin works out the units of the collected tests, asks
  `assign` for the split, keeps the tests of half `i` and reports the others as deselected. Without the option, it does
  nothing: `make check` on the Mac and every other run are unchanged.
- A malformed value, `i` outside `1..n`, or an `n` other than `SHARDS` stops the run with a usage error. The last keeps
  a stale command from running a third of the suite and passing.
- Each xdist worker collects the same tests and works out the same split, as xdist requires.

### C2. The times and their refresh (R1.3, R1.5)

- **`make shard-times`** (`python -m scripts.checks.shards measure`) runs the tests as `make check` does, with
  `--record-shard-times` into a temporary file, and writes `tests/shard_times.json` only if they all pass (R1.5's one
  command). The plugin sums each file's setup, call and teardown as the reports reach the controller, and names the
  files whose tests use `timings`; the list keeps both. The run leaves out AT-2's balance test, which checks the list it
  writes. It runs on the owner's Mac; CI's runners are faster or slower in proportion, not in order. *Changed in task
  1, 2026-12-13: the design read a `--junitxml` record, which would have parsed XML (bandit's S314) and named no
  budget files.*
- **When:** in each spec's measurement task, with the other numbers, and whenever a CI run shows the halves more than a
  fifth apart. Each run shows each half's time twice: as its job's time, and as pytest's last line, `N passed, M
  deselected in S s`.
- The list holds test file paths and seconds only, so it can be public.

### C3. The checks in parts (R2.1, R2.3, R2.4)

`run_all.py` gains groups built from the same check definitions, and the Makefile one target each:

| Group | Checks | Make target | Runs where |
|---|---|---|---|
| `all` (unchanged name) | the quick checks, `tests` (the whole suite, coverage part `all`), `coverage` (adds up `all`), `audit` | `make check` | the Mac |
| `quick` | the quick checks and `audit` | `make check-quick` | CI's `static` job |
| `shard-1`, `shard-2` | `tests` with `--shard i/2`, coverage part `shard-i` | `make check-shard SHARD=i` | CI's `tests` jobs |
| `coverage` | `coverage`, adding up `shard-1` and `shard-2` | `make check-coverage` | CI's `check` job |

- Every target runs the same way on the Mac (R2.3); `make check-shard SHARD=3` is a usage error, as in C1.
- **The union** (R2.3): `quick`, the shards and `coverage` together hold exactly `all`'s checks, with `tests` replaced
  by its shards, which together run exactly its tests (C1). A unit test checks the first; the property P1 the second.
- `make check` keeps its order, its one line per check and its time (R2.4): the tests write their coverage to a file of
  their own instead of reporting it, and the coverage check adds up one file before it reports. The difference is a
  second or two.
- `Check` gains an optional environment, for `COVERAGE_FILE`.

### C4. The coverage added up (R2.2)

- **Each test check writes its own data file,** `.coverage.<part>` (`.coverage.all`, `.coverage.shard-1`), through
  `COVERAGE_FILE`, with `--cov-report=` so that pytest-cov writes no report. pytest-cov already adds up its workers'
  files into that one. The files are already git-ignored (`.coverage.*`).
- **The coverage check** (`coverage_gate.py`, `--parts all` or `--parts shard-1 shard-2`), through coverage's own API:
  1. any part's file missing fails the check and names the part: "no coverage from shard-2: did its tests run?";
  2. the parts are combined into `.coverage`, keeping the part files, so the check can run again;
  3. it writes `coverage.json` and prints the terminal report, missing lines shown and covered files skipped, as the
     tests printed it before;
  4. it compares lines and branches with the thresholds, as today.
- `relative_files = true` joins `[tool.coverage.run]`, so files recorded on two runners always add up, even if a
  checkout's path ever differs.

### C5. The workflow (R1.1, R2.1, R2.5, R3.2)

`.github/workflows/ci.yml`:

| Job | Needs | Runs | Notes |
|---|---|---|---|
| `static` | | set-up, `make check-quick` | the quick checks and the audit, beside the tests (R2.1) |
| `tests` | | set-up, `make check-shard SHARD="$SHARD"`, upload `.coverage.shard-N` | a matrix over `shard: [1, 2]` with `fail-fast: false`, so that both halves report; shown as `tests (1)` and `tests (2)` |
| `check` | `static`, `tests` | the results, then checkout, uv, the locked environment, download the parts, `make check-coverage` | `if: ${{ !cancelled() }}`, so that it runs when a job before it failed, and fails |
| `pr` | | unchanged | on pull requests only |

- **`check` passes only if every job before it passed** (R2.5): its first step reads `needs.*.result` through an
  environment variable and fails on anything but `success`, naming the job and how it ended. Without that step, a
  required job whose needs failed would be skipped, and GitHub counts a skipped required check as passed. If the whole
  run is cancelled, `check` is cancelled with it, which doesn't pass either.
- **The set-up** of `static` and `tests` is today's: checkout with the whole history, setup-uv, the tools' cache, `make
  setup`. `check` needs only the Python environment and the source, for coverage to read the lines.
- **The parts travel as artifacts:** `actions/upload-artifact` and `actions/download-artifact`, pinned by commit like the
  others, `include-hidden-files: true` (the data files start with a dot), kept one day.
- **The rules the workflow tests keep:** every job has a limit of at most 10 minutes; the shard number reaches the shell
  through `env`, never `${{ }}` inside a `run`; permissions stay `contents: read`.
- **The matrix and `SHARDS`:** a test checks that the matrix lists `1..SHARDS`.
- **The ruleset doesn't change.** `check` and `pr` are still the names it requires; the runbook gains a line saying that
  `check` is now the job that waits for the others.

### C6. The runner named (R3.2)

`run_all.py` prints `runner: <processor>, <n> cores` before a group that runs tests: the model from `/proc/cpuinfo` on
Linux and from `sysctl -n machdep.cpu.brand_string` on macOS, the cores from `os.cpu_count()`. A pure function reads
the model out of `/proc/cpuinfo`'s text; if there's no model to read, it prints `unknown`. It runs on the Mac too, so
it isn't a CI-only variant.

### C7. Measuring (R3)

- **Expected,** from today's times: each half collects for about 10 s on a runner, then runs about 75 s of tests on a
  fast runner or 160 s on a slow one; with 16 s of set-up and a `check` job of about 20 s after the slower half, a run
  takes about 2 minutes when both halves get fast runners and 3½ when either gets a slow one. With seven runners in ten
  slow, as in `mvp-gate`'s runs, nine runs in ten would have a slow half, so the median should be near 3½ minutes:
  under 4, with about half a minute to spare.
- **Measured** as in `mvp-gate`: ten runs of the spec's last commit, one after another, each from its start to the end
  of its last job; each job's time and its runner's processor from the logs; `make check` once on the owner's Mac.
- **If the median isn't under 4 minutes** (R3.3), `SHARDS` goes to 3, the matrix with it, the ten runs again; three
  halves would take about 2½ minutes on slow runners. The report says which.

### C8. The docs (R4.2)

- `quality.md`: in CI, `make check`'s parts run as parallel jobs, the coverage added up in the last; the halves' times
  refreshed with `make shard-times` at each spec's end.
- `docs/runbooks/github-setup.md`: the line about `check` (C5). The README's status and `product.md`.
- ADR-0001: no new Python package, so no note. The two artifact actions are GitHub's own.

## Error handling

| Case | What happens |
|---|---|
| A half's tests fail | Its job fails; the other half still runs to the end (`fail-fast: false`); `check` fails, naming the half |
| A half never uploads its coverage | `check` fails before the gate: the job ended in failure, or, if it didn't, the coverage check names the missing part |
| `--shard` malformed, out of range, or with another `n` than `SHARDS` | A usage error, before any test runs |
| A new test file not in the times list | It counts the median time and lands in a half; nothing fails |
| The halves drift apart | Nothing fails: the job times show it, and the next refresh fixes it (C2) |
| A job is cancelled, or times out | `check` reads `cancelled` or `failure` and fails |
| The whole run is superseded by a newer push | Every job is cancelled, `check` too: the newer run decides |

## Correctness properties

| # | Property | Requirement |
|---|---|---|
| P1 | For any units with any times and any number of halves from 1 to 4, `assign` puts every unit in exactly one half, and gives the same split whatever order the units come in | R1.2, R1.3 |
| P2 | For any units, the halves' sums differ by at most the largest unit's time | R1.3 |
| P3 | For any results of the jobs before it, `check`'s first step passes exactly when every one is `success` | R2.5 |

P2 is the longest-first rule's guarantee. On today's times the largest unit, `budget`, is about 117 s; the 10% of R1.3
is checked on the committed list itself.

## Testing strategy

- **Unit:** the units and the median for a missing file; reading a JUnit record into times; `--shard` parsing and its
  errors; the coverage check with a missing part, with two parts added up and with a floor crossed (small data files
  written through coverage's API); the cpuinfo reader; the groups' union (C3); the workflow's jobs, needs, matrix,
  limits and pins; the results step, run in a shell on each kind of result.
- **Property:** P1 to P3, pure.
- **Integration:** the plugin on a small tree of test files through `pytester`, already loaded by the root conftest:
  `--shard 1/2` and `2/2` collect disjoint sets whose union is the whole; a file added later lands in one; the files
  with a budget test stay together; and a run without a budget test doesn't start the timing process.
- **Acceptance:** AT-1 to AT-7. Two parts run outside the suite, because they need GitHub or the whole suite:
  - the real suite collected once whole and once per half, its node ids compared, recorded in the report: about 45 s,
    too slow to repeat in every run of the gate;
  - a draft pull request with one test made to fail in the second half, to see `check` fail on GitHub, then closed
    unmerged (AT-4).

## Cost

Nothing. Standard GitHub-hosted runners are free on a public repository, and the artifacts it keeps (two coverage
files of under a megabyte, for a day) count against no paid quota. A run uses one to two runner-minutes more than today,
for the extra set-up and collection. Nothing reaches AWS.

## Build order (input to tasks.md)

1. **The split:** `scripts/checks/shards.py`, the plugin, `tests/shard_times.json` and `make shard-times` (C1, C2).
2. **The coverage parts and the groups:** the coverage check adding up parts, the run_all groups, the make targets, the
   runner's line (C3, C4, C6).
3. **The workflow:** the four jobs, the results step, the workflow tests, the runbook line, and the draft pull request
   that fails on purpose (C5).
4. **The measurements and the report:** the ten runs, three halves if needed, `make check` on the Mac, the docs, the
   report and the sign-off (C7, C8).

## Open points for the owner

None. The one decision of the requirements, the 5-minute budget, is taken; three halves, if needed, are already decided
by R3.3.
