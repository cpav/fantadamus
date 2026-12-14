# Spec report: `mvp-app`

2026-12-14 · Phase 3, third spec · **Signed off by the owner on 2026-12-14** (task 6.4)

The review before going online asked for five things before the endpoint (its R3 to R7), and this spec built all five.
The answers now come from one application, `advice/`, built once and asked for each user, with the MCP tools as thin
adapters over it. Every private file goes through one interface, and every store is built from one home. There is one
way to gather a player's facts and one way to price his events, one registry of facts and pages, one name per fact,
and each small rule is written once. Nothing a player sees changed but one field's name: after each task, every read
tool's answer on a copy of the owner's home was compared with the one before, and all 152 were identical. The
exception is the match card's chance of scoring in the match, now `p_scores_in_match`.

## What the spec delivered

- **Private files behind one interface** (task 1, #215; R1, R2). `lake/files.py`'s `Files` reads, writes, appends and
  lists. `LocalFiles` is the one implementation today, and S3 will be one more. The league's rules, the squads, the
  fielded lineups, the four logs, the calibration sets and the robots cache all use it. `Stores.at(home)` builds every
  store from one folder, and every command takes `--home` (`data/local/` by default).
- **One application, thin adapters** (task 2, #216; R3, R4). The advisor and each answer's logic moved out of `mcp/`
  into `advice/`. `build_app` wires everything once, and each tool asks the app for the user making the call. Two users
  of one server get their own answers (`test_two_users.py`).
- **One way to gather, one way to price** (task 3, #217; R6). Calibration gathers a player's facts through the
  answers' own `MatchRows`, leaving the official lineups out, since it scores the forecast. A real round's events are
  priced by the engine's `real_points`, and Classic's values exist once.
- **One registry, one name per fact, an old home moved** (task 4, #218; R5).
  - `domains/registry.py` lists every fact, page and submit tool once. The collector's loop, freshness, the schedule's
    cadences, the submit tools, the `collect` tool and the command line all derive theirs from it.
  - `Table.of` writes each silver table's SQL from its row model.
  - Six tables and two bronze folders took their fact's name. `lake/migrate.py` moves an old home the first time it's
    opened: it keeps a copy, refuses a clash before renaming anything, and writes `layout.json`.
  - The contracts moved to `contracts/<domain>/`, each with its changelog.
- **Each small rule written once** (task 5, #219; R7).
  - The time zone, months and roles are in `core/`.
  - Name matching is `named`, `named_rows` and `resolve_all`.
  - The shared caveats come from `PlayerFacts.caveats`.
  - The collector's notes come from `noted`, and the likeliest scorers from one ranking.
  - The readers share `page_title`, `first_problem` and `whole`.
  - `finished_round` lives with the fixtures. Three functions only tests used left `src/`.
  - The card's `p_scores` is now `p_scores_in_match`, and the prompt, the answer formats and the tool say so.

## The answers, compared at each step (AT-9)

Each comparison ran on a fresh copy of the owner's home, at the same fixed time, with every request refused. It
recorded every read tool's answer and the 22 tools' input schemas, and compared them field by field (never a value)
with the step before.

| After | Compared | Identical |
|---|---:|---:|
| Task 1: files and home | 130 answers | 130 |
| Task 2: the move to `advice/` | 130 answers | 130 |
| Task 2: one app, wired once | 152 (with the input schemas) | 152 |
| Task 3: gathering and pricing | 152, and 5 calibration reports | 152, and 5 |
| Task 4: the registry | 152 | 152 |
| Task 4: one name per fact, the home moved | 152 | 152 |
| Task 4: the contracts moved | 152 | 152 |
| Task 5: the small copies | 152, with `match_card:p_scores` renamed | 152 (without the rename, the 24 cards differ, nothing else) |

On the copy of the owner's home, the move kept 2,037 of the lake's 2,038 files; the one that went is the retired
walking skeleton's. Its copy, `lake.before-mvp-app/`, holds all 2,038.

## The gate

| | Before (`mvp-split-ci`) | After (this spec) |
|---|---:|---:|
| CI, ten runs: median | 185 s | **194 s** (193.5) |
| CI, ten runs: range | 149 to 208 s | 160 to 238 s |
| `make test-fast` on the owner's Mac | — | 14 to 15 s warm (six runs; the first after a fresh `uv sync`, 30 s, compiles every module) |
| `make check` on the owner's Mac | 337 s | 321 s (task 5's branch) |
| Tests | 1,985 (task 1's branch) | 2,061 (task 5's branch: 2,051 run, 10 skipped), and AT-11's three |

The ten runs, one after another, of [run 49324927473](https://github.com/cpav/fantadamus/actions/runs/49324927473)
(#220's head): its first attempt and nine re-runs, each from its start to the end of its last job. All ten passed.
The median is 9 s above `mvp-split-ci`'s 185 s and stays under the 4-minute target (R8.3); in the slowest run, 238 s,
both halves took over three minutes (184 s and 206 s).

| Run | Wall | `tests (1)` | `tests (2)` | `static` | `check` |
|---:|---:|---:|---:|---:|---:|
| 1 | 193 s | 143 s | 172 s | 27 s | 16 s |
| 2 | 178 s | 107 s | 161 s | 27 s | 10 s |
| 3 | 238 s | 184 s | 206 s | 29 s | 22 s |
| 4 | 160 s | 136 s | 137 s | 30 s | 14 s |
| 5 | 175 s | 144 s | 97 s | 21 s | 20 s |
| 6 | 199 s | 112 s | 176 s | 32 s | 14 s |
| 7 | 186 s | 137 s | 165 s | 23 s | 13 s |
| 8 | 206 s | 182 s | 185 s | 24 s | 12 s |
| 9 | 194 s | 169 s | 173 s | 26 s | 13 s |
| 10 | 208 s | 186 s | 169 s | 26 s | 14 s |

## Tests that changed, and why (R8.2)

- **Where they import from:**
  - task 2's paths to `advice/`, in the cameos, fixes and scoreline docs tests;
  - task 4's contract paths, in three contract-name tests;
  - task 5's imports of `finished_round` and of `draw_rounds`, now in `tests/draws.py`, in nine tests.
- **A harness's own wiring replaced by the real one:** the harnesses build the app through `build_app`
  (`tests/xy_harness.py`'s `harness_app`), as `serve` does.
- **A name the spec changed:**
  - 17 command-line tests from `--lake` to `--home` (task 1);
  - the renamed tables in about a dozen tests (task 4);
  - the card's `p_scores_in_match`, in two tests (task 5).
- **A function that left `src/`:** `player_form` (3 tests) and `recommended` (2 tests) are now tested through what
  they wrapped, `latest_by` and `ranked`.
- **A bound:** `mvp-split-ci`'s AT-7 compares up to its sign-off commit rather than `HEAD`, as it meant to.

## Faults by hand

Each change was tried with a fault put in by hand, and its tests caught every one. Examples: a store that skips its
`Files`, a tool wired without its user, a priced event left out, a wrong column type in `Table.of`, a home with both
names, and each of AT-8's copies put back. One of task 3's, a clean-sheet value changed in a place nothing reads, was
equivalent: nothing could catch it, because nothing used it.

## Acceptance tests

| Test | Result |
|---|---|
| AT-1 and AT-2: private files behind `Files`; one home | Pass |
| AT-3 to AT-5: thin adapters; a user per call; wired once | Pass |
| AT-6: the registry | Pass. Every consumer's table equals the registry's, rather than a test page added to it |
| AT-7: one way to gather and to price | Pass |
| AT-8: the copies and leftovers | Pass. All 15 cases red on task 4's code, green on task 5's |
| AT-9: the answers compared | Pass, as above |
| AT-10: ten CI runs and `make test-fast` | Pass: median 194 s, none failed; `make test-fast` 14 to 15 s warm |
| AT-11: no package added, the docs updated | Pass |

## Decisions taken in the spec

- **The guard's rules for before the remote stay.** R7.1 asked for them to go. `scripts/hooks/guard.py` guards the
  coding agent's own commands, and the agent doesn't loosen its own guard, approved or not. It's yours to do by hand
  (decision 2).
- **Name matching is two functions, not one.** `named` places one name. `named_rows` finds a player's rows, where the
  rows that name him win over rows that only share his surname. Checking row by row would count both when one outlet
  writes his whole name and another only his surname, and the answers would change.
- **Silver tables renamed in place, not rebuilt.** A table's `_table.json` doesn't name it, and its files are named by
  month, so a rename keeps it in step with bronze.
- **The prompt kept its size.** The note on `p_scores_in_match` replaced words in the same bullet, because
  `mvp-scoreline`'s AT-8 keeps the prompt at 12,911 characters.
- **AT-11 compares up to `HEAD`.** The sign-off pins it, as `mvp-split-ci`'s AT-7 was pinned.

## Cost

Nothing new: no package, service or account (R9.1).

## Open risks

- **The first run on the owner's checkout moves its home.** The schedule's launchd job runs from that checkout. The
  first run after these commits are pulled renames the lake's folders and keeps the copy beside it. On a copy of the
  owner's home that took a moment and changed no answer.
- **The guard's dead rules** stay until you remove them.

## Decisions for the owner

1. **Sign the spec off?** Signed off on 2026-12-14 ("Sign off, go on"). Every acceptance test passes, and every
   answer is as it was, but for the one renamed field.
2. **The guard's pre-remote rules:** remove them yourself, or keep them? Recommended: remove them. With the remote
   set, they can never apply. They're `_push_problem`'s first check and the `git remote add` and `gh repo create`
   checks in `scripts/hooks/guard.py`, with `test_pre_go_ahead_blocks_any_push`.
3. **Next:** the endpoint itself, starting with ADR-0002 (Terraform or CDK) and ADR-0003 (account, region, deploy
   identity). Recommended: yes, as `product.md` has it.

## Next

Phase 3's endpoint: the remote MCP server on the platform `tech.md` names, with the budget alarm in the bootstrap,
the deploy gate and the first smoke test. Its spec starts with those two ADRs.
