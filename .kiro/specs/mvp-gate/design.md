# Design Document: `mvp-gate` (Phase 3, first spec)

Status: **Approved by the owner, 2026-12-06**, with both open points as recommended · From the approved
[requirements](requirements.md) (2026-12-06, both decisions as recommended), amended below (R3.1 and the glossary) · Research: the code on `main`, the suite timed test
by test, the set-up of a through-the-tools test timed part by part, the lockfile tried with each change, and the whole
mutation set run once, all on the owner's Mac on 2026-12-06

## Overview

Nothing under `src/` changes. The spec changes how the tests are selected and set up, two lines of dependencies, one
make target and the weekly workflow:

1. **`make mutate` runs again** with pytest held at 9.1.1, the last version before the one `mutmut` 3.7 can't read.
2. **Its two gaps close:** two test files join its selection, and one test checks the chances an override's advice
   keeps. Then the whole set runs once and its new survivors are read.
3. **Property tests that reach the disk are marked** `disk`, run 100 examples in the gate and 500 in a thorough run, and
   leave `make test-fast`. A guard fails any property test that reaches the disk without the mark.
4. **`sqlfluff` leaves, and Phase 0's tests of ruff and mypy move** to the thorough run, which runs weekly in CI and at
   each phase gate.
5. **A through-the-tools test copies its round** instead of building it, where the copy is the same round.

## What it builds on

- **`make check`** (`scripts/checks/run_all.py`): the quick checks side by side, then the tests alone, with the `ci`
  Hypothesis profile and coverage, on four workers. CI runs the same command (`.github/workflows/ci.yml`).
- **The layers** (`tests/conftest.py`): each test is marked with its layer by its folder, and the unit and property
  layers get pytest-socket's `disable_socket`. `make test-fast` runs `-m "unit or property"` with the `dev` profile.
- **The profiles** (`tests/hypothesis_profiles.py`): `ci` at `hypothesis_ci_examples` (500, a threshold that only
  rises), `dev` at 50, both without deadlines.
- **The mutation set** (`pyproject.toml`'s `[tool.mutmut]`, `make mutate`): the modules, the fast tests run against
  them, and four files it ignores because they reach the lake. A Perl `alarm` stops the run after 10 minutes; it stops
  `uv` and the process `uv` started (checked: a child of `uv run` was gone when its parent was).
- **Two harnesses** set up most through-the-tools tests: `a_round` (`tests/lineup_harness.py`, 185 uses in 49 files)
  and `tools` (`tests/xy_harness.py`, 85 uses in 30 files; `a_round` calls it). `tests/lineup_speed.py` already builds
  a round once and copies it for each timing (`mvp-store` C7), so a copied round is known to work.
- **The weekly workflow** (`.github/workflows/audit.yml`): Mondays at 06:00 UTC, `make check-audit`, and GitHub's
  e-mail when it fails.

## Components

### C1. `make mutate` again (R1, R7.2)

- **pytest held below 9.2 for the whole suite**, `"pytest>=9.1,<9.2"` in the dev group, with the reason beside it. The
  lockfile keeps one version of each package for every group, so a hold in the mutation group alone would hold the
  whole suite anyway, unless the two groups were declared apart: then `make mutate` would install a second set of test
  tools, and the mutation group would repeat Hypothesis, pytest-timeout, pytest-socket and the rest of the dev group's
  test tools, two lists to keep in step. pytest 9.1.1 was the suite's version until #177 on 1 December. Tried on a copy
  of the lockfile: the hold changes one package, pytest 9.2.0 to 9.1.1, and nothing else.
- **Dependabot** skips pytest `>=9.2` beside its libcst and `mutmut` rules. The reason says what lifts all three: a
  `mutmut` that reads `nodeid` and installs on the Intel Mac, which today means libcst shipping a macOS x86_64 wheel.
- **A run that can't start fails.** Found here: `perl -e 'alarm shift; exec @ARGV'` exits 0 when the command can't be
  started, so `make mutate` passes without running anything if `uv` is missing. The target gets `exec @ARGV or die`,
  and fails with the reason. A run whose stats fail already exits 1 (checked on pytest 9.2.0).
- **The whole set in two parts (R1.5).** Run here with pytest 9.1.1, the whole set, 6,370 mutants, took 11 minutes 28
  seconds, past its 10 (Phase 2's 5,603 took 8). So `make mutate` runs in two named parts, each under its own 10
  minutes, selected by mutant name as `ONLY` already is: `PART=engine`, `engine/*`'s 2,422 mutants, and `PART=rest`,
  the 3,948 in `domains/`, `lake/` and `web/`. By today's run, about 4½ and 7½ minutes. `make mutate` with neither runs
  both, one after the other; a phase gate runs it so. `ONLY=` keeps working for a task's own functions.
- **ADR-0001** gets a dated note: pytest held below 9.2, and why.

### C2. The mutation set's gaps, and one full run (R2)

- **The selection** gains `tests/property/fixes/test_record.py` and `tests/unit/fixes/test_review_log.py`.
- **The override's chances** (R2.2): in `tests/unit/review/test_advice.py`, which the selection already runs, a test
  logs an override with its answer's players and asks `last_advice` for it: the advice's `chances` are those players'
  chances of starting. The test beside it today, `test_an_override_shows_the_advice_it_was_priced_against`, compares
  `Advice` objects, and `chances` is left out of their comparison (`compare=False`), so dropping them passes it.
- **The selection skips marked tests** with `-m "not disk"` (C3). The per-file `--ignore`s that the mark then covers go;
  `tests/property/xy/test_as_of.py`'s stays, since it is pure and slow, not disk-bound.
- **The full run** (R2.3, R2.4) comes once C2 and C3 have landed, so that it runs the selection as it will stay. Each
  survivor in code changed since 2026-11-24 (`mvp-cameos`, `mvp-next-round`, `mvp-scoreline`) is applied to the code
  and run against the slower tests, as the Phase 2 report did, then caught by a new fast test or recorded with why.
- **What today's run found,** for scale: 5,834 of the 6,208 mutants the fast tests reach caught (94.0%, against Phase
  2's 97.7%), 374 surviving (125 then) and 162 not reached, as then. The new survivors are mostly in what
  `mvp-scoreline` and `mvp-cameos` changed while `mutmut` couldn't run: the recalibration (160 in `domains/` and
  `engine/`), the outfield model (44), the keepers (20) and the simulation (59, from 37). The task reads them.

### C3. Property tests that reach the disk (R3)

**The mark.** `disk`, registered in `pyproject.toml` beside the layers, and a decorator in `tests/hypothesis_profiles.py`
that applies it with the right number of examples:

```python
def disk_bound(test):  # a disk-bound property test (mvp-gate R3)
    return pytest.mark.disk(settings(max_examples=examples(disk=True))(test))
```

`examples(disk)` reads the loaded profile: `thorough` gives `hypothesis_ci_examples` to every test; `ci` gives it to a
pure test and `hypothesis_disk_examples` to a marked one; `dev` gives 50. The new threshold is in
`config/thresholds.toml` at 100, direction `up`; `scripts/checks/thresholds.py` already lets a new key in and refuses it
falling. `hypothesis_ci_examples` doesn't change.

**The guard** (R3.4), in a `tests/property/conftest.py`:

- at collection, an unmarked property test that asks for `tmp_path` or `tmp_path_factory` fails, naming the mark;
- while an unmarked property test runs, an audit hook (`sys.addaudithook`, installed once per worker) fails any
  operation that writes: a file opened for writing, a folder made, a file moved or a process started. The
  Hypothesis database under `.hypothesis/` is let through. Reading is never blocked, so imports and saved pages work as
  today. pytest-socket blocks the network the same way for this layer already.

A lake or an MCP client can't be reached without making a folder and writing to it, so the hook catches both.

**The 11 files that reach the disk today**, 19 tests and 143 summed seconds:

| Kind | Tests | What happens |
|---|---|---|
| Hypothesis tests that write a lake, a log or a temporary folder | `alerts/test_check.py` P1, `collect/test_forecast.py` P6, `store/test_same_answers.py` P4, `collect/test_fetch.py` P1 and P2, `review/test_record.py` P5, `xy/test_decision_log.py` P8, `fixes/test_retry.py` P2 (two), `collect/test_read_page.py` P8, `lineup/test_squads.py` P8 (two) | Marked `disk_bound`; the guard decides the list, and anything it flags beyond these is marked too |
| Tests with no Hypothesis examples, run once | `sources/test_no_number_moves.py` P5 (26 s), `cards/test_card.py` P4 and P5 (16 s) | Moved to `tests/integration/` under the same names, where they run as today. Fewer examples can't speed them, and they are integration tests in all but their folder (the review's R9). **R3.1 doesn't offer this; the amendment below does** |
| Pure tests in a file that also reaches the disk | `alerts/test_check.py` P3 and P4 | Unchanged, unmarked: the guard works test by test |
| Hypothesis tests that write a lake, outside `tests/property` | `integration/store/test_append.py` P1 (34 s), `test_newest.py` P5 (24 s), `test_stopped.py` P3 (7 s) | Marked `disk_bound` where they are: they are disk-bound property tests in the integration layer, at 500 examples today. **Also in the amendment below** |

The review's two candidates for restating as pure need none: the as-of reads (`xy/test_as_of.py`) became pure with
`mvp-store`, and "context moves nothing" runs no examples, so it moves instead.

**`make test-fast`** runs `-m "(unit or property) and not disk"`. Of its 63 summed seconds today, the marked and moved
tests are 38.

### C4. The thorough run (R3.3, R4.3; decision 2)

- **`make check-thorough`**: a group `thorough` in `run_all.py`, one check: `pytest -m "property or disk or selftest"
  -n 4 --dist worksteal`, with the profile `thorough` and without coverage. Every property test runs 500 examples, the
  marked ones in the integration layer included, and Phase 0's two tests run. `check_env` takes the profile as an argument, `ci` by default.
- **Weekly:** a second job in `audit.yml`, `thorough`, with the same pinned steps as CI's `check` job and
  `make check-thorough`, `timeout-minutes: 20`, read-only permissions. A failure e-mails the owner as the audit's does.
- **At phase gates:** `quality.md` puts `make check-thorough` in the phase gate's list, beside `make mutate`.

### C5. What tests the tools leaves the pull-request gate (R4)

- **`sqlfluff`:** out of `run_all.py`'s quick checks, `.pre-commit-config.yaml`, `.sqlfluff` and the dev group. Tried
  on a copy of the lockfile, eight packages leave with it: sqlfluff, chardet, diff-cover, jinja2, markupsafe, regex,
  tblib and tqdm. None is used elsewhere.
- **A `.sql` file brings it back** (R4.2): a test in `tests/unit/test_repo_hygiene.py` lists the tracked `*.sql` files
  and fails on any, with "a SQL file needs `sqlfluff` back in `make check` (`engineering-foundation` R4.3)".
- **Phase 0's two tests:** `test_at1_format_lint_gate` and `test_at2_type_gate` get a `selftest` mark, registered
  beside `disk`. `make check`'s pytest runs `-m "not selftest"`; the thorough run runs them, unchanged.

### C6. A through-the-tools test copies its round (R5)

What a test's set-up costs today, on the synthetic round, timed six times each on the owner's Mac:

| Part of a test | Without coverage | With coverage, as the gate runs |
|---|---:|---:|
| The tools registered and the client opened (`tools`) | 0.14 s | 0.31 s |
| `a_round`'s set-up: that, and the table, takers, rules and squad stored | 0.30 s | 0.58 s |
| The same round copied, then the tools registered | 0.15 s | 0.33 s |
| The set-up and a first question, which reads the pages | 0.75 s | 1.49 s |
| An asked round copied, then a question | 0.45 s | 1.01 s |
| A later question in the same round | 0.17 s | 0.46 s |

Three parts, in the order they pay:

- **The set-up, copied** (R5.1), inside `a_round`, for every test, with no change to any test. The first `a_round` of a
  worker with a given set of options builds its round in a folder of the worker's own (a temporary folder made once per
  process and removed at its exit): the table, the takers, the rules and the squad stored, through the tools, at the
  harness's clock. Every later call with the same options copies that folder into the test's own and opens it with
  `table=False, league=False, squad=False`, as `lineup_speed.py` does. The key is a hash of every option `a_round`
  takes: the matches, the players, the pages and the switches. The test's fake web is given the set-up's requests, so
  what a test counts is what it counted before.
- **The asked round, copied,** for the 33 tests whose first statement in the round is a question whose answer they don't
  use: a warm-up. They ask for it with `a_round(..., asked=True)`: the round as that first `best_lineup` at the
  harness's clock left it, its pages read and its answer in the decision log, built once per worker and copied. Each of
  the 33 is checked by the task (R5.4): if it reads anything the warm-up's own run would have changed, it stays as it is.
- **The tools registered once** (R5.2), only if the task measures it to pay once the copies are in. It would cache, in
  the test harness only, the schemas the MCP library makes from each tool's signature, keyed by the function's code;
  every closure over a new `Advisor` has the same code and so the same schema. No product code changes for it, and it
  needs a test that fails if a cached schema ever differs from a fresh one. Otherwise it waits for the review's R4,
  where one server serves every user and the question doesn't arise.

**What can't leak between tests:** each test opens its own copy; the cached folder is never opened by a test; a worker's
folder is its own process's; two option sets share a folder only if their hash does, and the hash covers every option.

### C7. Measuring the gate (R6)

- **CI's median** (R6.1): the spec's last pull request is run ten times (`gh run rerun`, one after another, since CI's
  concurrency group cancels a run that overlaps), and the median of the ten attempts' durations, from each attempt's
  start to its finish, is reported with the ten times.
- **On the owner's Mac** (R6.3): `make check` once and `make test-fast` three times, before (in the requirements) and
  after; the summed time per layer from one `--junitxml` run with the gate's profile and coverage, as measured for the
  requirements.
- **If the median isn't under 4 minutes** (R6.4), the report says by how much, with the slowest tests and layers, and
  proposes the next step to the owner.

**What the changes are expected to save,** in the suite's 1,498 summed seconds (coverage on, the owner's Mac), from the
times above:

| Change | Saved |
|---|---:|
| The disk-bound Hypothesis tests at 100 examples: 101 s in `tests/property` and 65 s in `integration/store` at 500 | about 133 s |
| Phase 0's two tests out of the gate | 7 s |
| The set-up copied for about 150 round tests, and the asked round for 33 warm-ups | about 56 s |
| **Sure, together** | **about 196 s, 13%** |
| The tools registered once, if a cache can take most of their 0.31 s, for about 270 uses | up to 68 s more |

The median run's tests take about 273 of its 296.5 seconds. Taking 13 to 18% off them puts the median at **about 4.1 to
4.4 minutes**: well inside the 5-minute budget, but likely not under the 4 minutes R6.1 asks for. The review's estimate,
half of the suite, assumed a first question in nearly every test, which only 33 tests ask as a warm-up. The three moved
tests and the faster `make test-fast` save nothing in CI. Open point 2.

### C8. The docs (R7.3)

- `quality.md`: the lint row without `sqlfluff`; the profiles paragraph with `thorough` and the disk-bound count; under
  "Never weaken a gate", the owner's approval of 2026-11-24 for the disk-bound count; the phase gate's runs (`make
  check-thorough`, `make mutate`); `make test-fast` without the marked tests.
- ADR-0001: a dated note, `sqlfluff` retired until a `.sql` file exists, and pytest held below 9.2.
- `.github/dependabot.yml` (C1); the README and `product.md` when the spec is signed off.

## Amendment to the requirements, approved with this design

- **R3.1**, the words in bold added: "Every disk-bound property test SHALL either be restated as a property of a pure
  function, where what it states is about one (…), or be marked as disk-bound**, or, where it runs no Hypothesis
  examples, move to the integration layer, where it runs as today**." AT-4 says the same. Three tests take that route.
- **The glossary's "disk-bound property test"**: a Hypothesis test that reaches the disk, the lake or the tools, **in
  whichever layer it is**, not only under `tests/property`. Three more tests are marked (C3). The guard (R3.4) stays on
  the property layer, where a pure test is the rule.

Both follow the owner's approval of 2026-11-24, "disk-bound property tests run 100 examples in the pull-request gate".

## Error handling

| Situation | What happens |
|---|---|
| An unmarked property test writes, makes a folder or starts a process | It fails, naming the `disk` mark (C3) |
| An unmarked property test asks for a temporary folder | It fails at collection, naming the mark |
| `uv` or `mutmut` can't be started | `make mutate` fails with the reason (C1) |
| A run's stats can't be collected | `mutmut` exits 1 and `make mutate` fails, as today |
| A part passes its 10 minutes | The alarm stops it, and the run fails; the report says which part, so that it can be split again |
| Dependabot proposes pytest 9.2 | It doesn't: the rule skips it, with its reason |
| A `.sql` file is committed | The hygiene test fails (C5) |
| A worker's round folder is missing (removed by hand) | The next `a_round` with those options builds it again |
| A test changes its copied round | Only its own copy; the cached folder is never opened by a test |
| The weekly thorough run fails | GitHub e-mails the owner, as for the audit |

## Correctness properties

| # | Property | Requirement |
|---|---|---|
| P1 | For any profile and either kind of test, `examples` gives 500 to a pure test under `ci` and `thorough`, 100 to a marked one under `ci` and 500 under `thorough`, and never fewer than the thresholds say | R3.2, R3.3, R3.6 |
| P2 | For any sequence of reads, writes, folders made and processes started inside an unmarked property test, the test fails exactly when one of them writes, makes a folder or starts a process outside `.hypothesis/`; a marked test is never stopped | R3.4 |
| P3 | For any options `a_round` takes, two calls give the same key exactly when the options are equal | R5.1, R5.3 |

## Testing strategy

- **Unit,** in `tests/unit/gate/`: P1 and P3 as Hypothesis tests over pure functions; `run_all`'s groups (`make check`
  without `sqlfluff` and with `-m "not selftest"`, the thorough group with its profile); the `.sql` hygiene test; the
  lockfile's pytest below 9.2 while its `mutmut` is below 3.8, so that a later bump can't break `make mutate` quietly.
- **The guard (P2),** with pytest's own `pytester`, already a plugin of the suite: small property tests written into a
  temporary project that write, make a folder, start a process and read, each run with and without the mark.
- **Integration,** in `tests/integration/gate/`: a copied round is the built round. For the option sets the suite uses
  most, the copy's tables hold the same rows as a round built fresh, and `best_lineup`, `match_card` and
  `player_outlook` answer the same; the same for an asked round. One test whose round is changed after the copy leaves
  the cached folder as it was.
- **Acceptance,** in `tests/acceptance/gate/`, one file per AT where a test can prove it: AT-3 (the override's
  chances, and the selection's files), AT-4 (the marks, the counts and the guard, through `pytester`), AT-6 (the
  ratchet), AT-7 (`sqlfluff` gone, Phase 0's tests in the thorough run only), AT-8 (C6's equivalence, the count of
  tests before and after, none skipped). `make mutate` failing when `uv` can't be found runs `make` with a `PATH` that
  has no `uv`, in a second.
- **Measured, in the report:** AT-1's run on one module, AT-2's whole run, AT-5's three runs of `make test-fast`, AT-9's
  ten CI runs, and AT-10's check that nothing under `src/` changed.
- **Mutation:** the new code is test code and `run_all.py`, which `mutmut` doesn't cover. Each component's tests are
  broken by hand once instead: the guard switched off, the disk count read as 500, the key leaving one option out, and
  the copy skipping the fake web's requests. Each must be caught.

## Cost

$0. No dependency added and eight removed; no service or account. The weekly thorough run uses free Actions minutes on a
public repository: two to three minutes a week, estimated from the property layer's 487 summed seconds with coverage
on, which roughly halves without it, over four workers.

## Build order (input to tasks.md)

1. **`make mutate` again** (C1) and the two gaps (C2's first three points): the hold, Dependabot, `exec … or die`, the
   selection, the override's test; one module run to the end.
2. **The disk mark** (C3): the decorator, the profiles, the threshold, the guard, the marks, the three moves, `make
   test-fast`.
3. **The thorough run and what leaves the gate** (C4, C5): `make check-thorough`, the weekly job, `selftest`,
   `sqlfluff`'s removal and the hygiene test.
4. **The copied round** (C6): the set-up copied, then the asked round, then the registration if it pays.
5. **The full mutation run** (C2's last point), its survivors read.
6. **The measurements, the docs and the report** (C7, C8), then the owner's sign-off.

## Open points for the owner

Both decided by the owner on 2026-12-06, as recommended ("Approve both"): the amendment is in the requirements, and
the 4-minute target stays, with R6.4 if it's missed.

1. **The amendment** (above): three tests that run no examples move to the integration layer instead of being marked,
   and three disk-bound Hypothesis tests in `integration/store` are marked too.
   - **Recommendation:** yes. The first is where the review's R9 put them and changes no test; the second is about 52 of
     the 196 seconds, and what you approved on 2026-11-24 describes them.
2. **The 4-minute target, now that it's measured.** These changes are expected to bring the median to about 4.1 to 4.4
   minutes (C7), not under 4 as the requirements estimated ("likely, not certain"): copying a round saves less than the
   review assumed.
   - **Recommendation:** keep the target, and build as designed. If the median ends above 4 minutes, R6.4 applies: the
     report says by how much and proposes the next step. The likeliest is coverage's faster core, which needs a newer
     Python and so belongs with the endpoint's platform, where the Python version is chosen anyway.
   - **The alternative** is to set R6.1 at 4½ minutes now, which these changes should meet with room to spare.
