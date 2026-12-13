# Spec report: `mvp-gate`

2026-12-12 · Phase 3, first spec · **Signed off by the owner on 2026-12-13** (task 6.4)

Phase 3 starts with the gate, as the owner decided on 2026-11-24. `make mutate` runs again on the Intel Mac, in two
parts that each finish inside 10 minutes, and its score is back above Phase 2's. Property tests that reach the disk run
100 examples in the pull-request gate and 500 in a thorough run that now runs every Monday. `sqlfluff` and Phase 0's
tool tests have left the gate. A test that goes through the tools copies a round built once instead of building it. The
test suite runs 26% faster on the owner's Mac, but CI's median over ten runs of the final commit is 328 s, above the
4 minutes the requirements aimed for and above the 5-minute budget too. The same commit's tests took 151 s on one of
GitHub's runners and 315 s on another, and seven of the ten runs got the slower kind. Nothing under `src/` changed: no
answer, number or schedule moved.

## What the spec delivered

| Task | Pull request | What it did |
|---|---|---|
| 1 | #197 | `make mutate` again: pytest held below 9.2, Dependabot told why, two named parts, a run that can't start fails; two files join the mutation selection; an override's chances tested |
| 2 | #198, #200 | The `disk` mark: disk-bound property tests at 100 examples in the gate and 500 in the thorough run, out of `make test-fast`; a guard that fails an unmarked property test that writes; three tests moved to the integration layer. #200 fixed the guard, which could stop the timing process's thread |
| 3 | #199 | `make check-thorough`, weekly in CI beside the audit; `sqlfluff` removed with eight packages; Phase 0's two tool tests in the thorough run only; `quality.md` and ADR-0001 |
| 4 | #201 | A through-the-tools test copies its round, built once per worker; 29 warm-up tests copy the round as their first question left it; each tool's schemas made once per worker |
| 5 | #202 | The mutation set's 263 survivors in changed code read: 226 caught by tests, 37 recorded as equivalent or harmless |
| 6 | this | The measurements, the docs and this report |

Before it, the requirements (#190), the design (#191) and the tasks (#193), each approved on 2026-12-06, and #192, which
moved filelock to 4.3.0 when the dependency audit started failing on every pull request.

## The gate, before and after

| Measure | Before (2026-12-06) | After |
|---|---|---|
| CI's pull-request gate | 296.5 s, the median of the last ten pull requests' runs; five over 300 | 328 s, the median of ten runs of the final commit (#203's head, run 49029925670): 174, 201 and 206 s on fast runners, 285 to 351 s on the other seven |
| The suite as `make check` runs it, back to back on the owner's Intel Mac | 412 s; 1,453 summed seconds over 1,838 tests | 303 s; 1,163 summed seconds over 1,899 tests |
| `make check`, every check, on the owner's Mac | 7½ to 9¼ minutes over Phase 2 | 6 min 32 s; 18 checks, 15 of them quick ones, all passing |
| `make test-fast` | 34, 36 and 43 s | 15.2, 17.0 and 25.3 s |
| A through-the-tools test's set-up, with coverage | 0.58 s, and 0.31 s of it registering the tools | 0.019 s, and 0.006 s |

By layer, in the same back-to-back runs (the spec's start, `7369c0c`, and its end), summed seconds:

| Layer | Before | After |
|---|---:|---:|
| Acceptance | 583 s, 455 tests | 473 s, 466 tests |
| Property | 487 s, 123 tests | 369 s, 120 tests |
| Integration | 365 s, 272 tests | 297 s, 285 tests |
| Unit | 17 s, 875 tests | 23 s, 915 tests |
| Contract | 1 s, 113 tests | 1 s, 113 tests |

The property layer's guard costs about 4% of that layer's time (106 s against 102 s without its hook), for the check
that keeps a disk-bound test out of the fast loop. The requirements' per-layer sums, made on 6 December under another
load, aren't comparable: these two runs were made one after the other.

## Where CI's time goes (R6.4)

- **The test step is nearly all of it,** as before: 151 s of a 160-second `make check` on a fast runner, 315 s of 333 s
  on a slow one. Set-up, the quick checks and the `pr` job take about 25 s.
- **The runner decides more than the spec could.** On one commit the tests took twice as long on seven runs of ten,
  with the same runner image and four workers. The "last ten pull requests" that the budget is measured on (`quality.md`)
  mix the two kinds by luck: before this spec, 223 to 404 s with a median of 296.5 s; today's pull requests of this spec
  ran in 227 to 329 s.
- **What the spec saved is real, measured on one machine:** the suite 412 s to 303 s back to back, every layer but the
  unit tests faster, `make test-fast` from 36 to 17 s. On a fast runner, the whole gate now takes under 3 minutes.

## Mutation testing

| | Phase 2 (2026-11-24) | At this spec's start | At its end |
|---|---:|---:|---:|
| Mutants | 5,603 | 6,370 | 6,370 |
| Caught, of those the fast tests reach | 5,316 of 5,441 (97.7%) | 5,843 of 6,208 (94.1%) | **6,070 of 6,208 (97.8%)** |
| Surviving | 125 | 365 | 138 |
| Time | 8 min, whole | 11 min 28 s, whole | `PART=engine` 6 to 7¼ min, `PART=rest` 3⅔ to 4 min |

The 263 survivors in code changed since Phase 2's run (`mvp-cameos`, `mvp-next-round`, `mvp-scoreline`) were read one
by one. 116 were caught by pure tests that the slices hadn't added to the selection, and 110 by four new test files: the
scoreline fit by hand, the card's and a keeper's terms at known values, the flip by the opponent's goals, and the
check's and proposal's parts. The 37 that stay are listed with why in #202: `strict=` on a `zip` of equal lists, solver
tolerances, `<` against `<=` on a uniform draw, counts reset before use, defaults every call overrides, a player with no
match, and a keeper's cameo at chance 0. The 101 in unchanged code are as Phase 2 recorded them.

## Found on the way

- **The dependency audit failed on every pull request** from about 6 December: some 30 advisories against filelock 4.2.4,
  a dev tool's dependency. #192 moved it to 4.3.0, the first release past Dependabot's cooldown with the fix.
- **`make mutate` passed without running** when `uv` couldn't be started: Perl's bare `exec` exits 0. Fixed in task 1.
- **The guard stopped the timing process's thread** (#200). The budget tests' timing process is started by a thread of
  one worker, which writes its result when it ends; if an unmarked property test was running in that worker then, the
  guard stopped the write and the budget tests waited out their 15 minutes. Now only the test's own thread is guarded.
- **A test that passed only in order:** `tests/acceptance/scoreline/test_simulation.py::test_at3_one_defence_moves_together`
  assumed the defenders' values at 0, and passed only after its module's first test had switched on `start_values`.
  Every test in the module now starts from the starting values.
- **The repository's git hooks point at a deleted worktree's environment.** Commits work only with a virtual
  environment's `bin` on the path. Reinstalling them needs the owner (decision 2).

## Acceptance tests

| Test | Proves | Result |
|---|---|---|
| AT-1 | `make mutate` from the lockfile on the Intel Mac; a run that can't start fails; Dependabot skips pytest 9.2 | Passed (task 1), and run on one module and on both parts |
| AT-2 | The whole set in its parts, inside their limits; each survivor in changed code caught or recorded; the share caught | Passed (task 5): 97.8% |
| AT-3 | The two pure files in the selection; an override's chances | Passed (task 1) |
| AT-4 | Every disk-bound property test marked or moved; the guard; 100 examples in the gate, 500 in the thorough run | Passed (task 2) |
| AT-5 | `make test-fast` runs no disk-bound test, under 20 s | Passed (task 2), median 17.0 s at the end |
| AT-6 | The ratchet holds both example counts | Passed (task 2) |
| AT-7 | `sqlfluff` gone; Phase 0's tests in the thorough run only | Passed (task 3) |
| AT-8 | A copied round is the built round; a cached tool lists as a fresh one; no assertion changed | Passed (task 4) |
| AT-9 | Ten CI runs of the last commit, median under 4 minutes | **Not met:** 328 s. R6.4: where the time goes and the next step are below |
| AT-10 | No dependency added; nothing under `src/` changed; the docs | Passed (task 6) |

## Decisions taken in the spec

The owner's: the requirements with both recommendations (a 4-minute target, the thorough run weekly), the design with
its amendment (three tests moved to the integration layer, three disk-bound tests in `integration/store` marked) and the
target kept, and the tasks, all on 2026-12-06; then "do all the tasks" on 2026-12-12.

The agent's, each in its pull request: the mutation selection keeps its per-file ignores rather than `-m "not disk"`;
the weekly job keeps the 10 minutes every job keeps; two warm-up tests keep their own warm-up; the tools' registration
is cached, in the tests only; the counts of AT-8 measured rather than asserted.

## Cost

$0. No dependency, service or account added; nine packages left the lockfile (sqlfluff and eight of its own) and
pytest went back one minor version. The weekly thorough job took 1 min 27 s on its first run.

## Open risks

- **pytest is held at 9.1.1** until a `mutmut` that reads `nodeid` installs on the Intel Mac, which waits for libcst to
  ship a macOS x86_64 wheel. Dependabot skips all three until then.
- **The cryptography allowlist entries expire on 2027-01-26** (carried from Phase 0); they're renewed every three months
  while development stays on the Intel Mac.
- **CI's 5-minute budget** is met only on the faster runners: the ten runs' median is 328 s (decision 3).
- **Three Dependabot pull requests wait for the owner** (#194 to #196).

## Decisions for the owner

1. **Sign the spec off?** Signed off on 2026-12-13 ("Sign off, split CI"). Every acceptance test passes but AT-9, which R6.4 answers above, and nothing under `src/`
   changed.
2. **Reinstall the git hooks** in `~/Documents/fantadamus`, so that they point at an environment that lasts:
   `uv run pre-commit install --hook-type pre-commit --hook-type commit-msg --hook-type pre-push`. Only you can.
   Done by the owner on 2026-12-13.
3. **CI's next step, since the median isn't under 4 minutes (R6.4).** The owner chose the recommendation on
   2026-12-13: the next spec, `mvp-split-ci`, splits the tests across two jobs.
   - **Recommendation:** split the tests across two jobs in CI, as a small spec of its own, before Phase 3 adds tests.
     Each half runs on its own runner at the same time, with coverage combined at the end, so the gate takes about half
     whatever runner each half gets; every check still runs, and minutes are free on a public repository. `make check`
     stays whole on your Mac, so CI no longer runs it in one piece (`engineering-foundation` R1.2 would be amended).
   - **The alternatives:** coverage's faster core, which needs Python 3.14 and so waits for the endpoint's platform
     and for the Intel Mac's wheels (libcst, cryptography); or keep the gate as it is, with the 5-minute budget met only
     when the runners are kind.

## Next

Phase 3 continues with `mvp-split-ci`, the tests in two CI jobs (decision 3), then the review's R3 to R7, one application with thin adapters, before the remote endpoint and its
ADRs (ADR-0002, ADR-0003), the bootstrap with the budget alarm, and the deploy gate.
