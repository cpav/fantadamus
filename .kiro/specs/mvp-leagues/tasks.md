# Implementation Plan: `mvp-leagues` (between Phase 3 and v1)

Status: **Approved by the owner, 2026-12-21** ("go ahead and do all tasks and stop at the end of the slice") · From the approved [requirements](requirements.md) and
[design](design.md) (2026-12-20 and 2026-12-21)

## How to read and run these tasks

- **One top-level task = one branch = one pull request**, named `<type>/lg-<n>-<slug>`. Sub-tasks are the steps inside
  it, each with its own test, written first and seen failing (red → green).
- **Before a task**, run `make task-check TASK=<n> SPEC=mvp-leagues`. Task 1's branch makes this spec the default.
- **Work in a worktree, never in `~/Documents/fantadamus`:** the owner's checkout is the one Claude Desktop and the
  owner's commands run from.
- **Tests for this spec** live in a `leagues/` folder in each test layer they need. Fixtures are synthetic: no league,
  team or player name of a real league goes in the repository.
- **Every task that touches the application compares the answers** (`mvp-app`'s answers tool) on a fresh copy of the
  owner's home; the pull request gives the counts.
- **Steps marked Owner** need the owner: a deploy's plan approved in chat, and the friend's agreement for task 5.

## Tasks

- [ ] 1. Nothing is replaced by accident: the guard, deployed first
  - Branch: `fix/lg-1-guard` · Depends on: none · ADRs: none
  - [ ] 1.1 This spec becomes the current one. `set_league_rules` stores nothing when rules that differ from the stored
    ones come without `same_league`, and returns `which_league`; equal rules, a first save and `same_league` store as
    today; the result says what it saved.
    - _Requirements: R2.1, R2.4_
    - _Test: `tests/unit/leagues/test_guard.py` (the table of design C3, rules rows); **P2**
      `tests/property/leagues/test_guard.py`; `tests/unit/checks/test_task_check.py`_
  - [ ] 1.2 `set_squad` does the same for an own squad that shares fewer than half its players with the stored one; a
    squad sharing half or more is stored as a transfer; a replaced own squad is kept under its time.
    - _Requirements: R2.2, R2.3, R2.4_
    - _Test: `tests/unit/leagues/test_guard.py` (squad rows); **AT-2**
      `tests/acceptance/leagues/test_at2_nothing_replaced.py` (the friend's case on synthetic data)_
  - [ ] 1.3 **Owner:** approve the plan of `make deploy`; the agent deploys and runs the smoke test.
    - _Requirements: R7.1, R7.3_
    - _Test: **AT-9** the deploy noted in the report, before any other task's_

- [ ] 2. A player has several leagues
  - Branch: `feat/lg-2-leagues` · Depends on: 1 · ADRs: none
  - [ ] 2.1 `league/leagues.py`: the index per player, league keys (`<player>--<n>`), names matched by `name_key`, at
    most five active, rename, set aside, bring back; no index is one unnamed league under the player's key.
    - _Requirements: R1.1, R1.2, R1.4, R1.5, R5.1_
    - _Test: `tests/unit/leagues/test_index.py`; **P1** `tests/property/leagues/test_isolation.py` (`disk_bound`);
      `tests/integration/leagues/test_index_s3.py` (two writers on `moto`)_
  - [ ] 2.2 `advice/leagues.py`'s `which`; the `leagues` tool; `set_league_rules` and `set_squad` save to a named
    league, make a new one for a name the player doesn't have, and ask for the first league's name before the second.
    - _Requirements: R1.3, R1.4, R2.1, R2.2, R3.4_
    - _Test: `tests/unit/leagues/test_which.py`; **AT-1** `tests/acceptance/leagues/test_at1_leagues.py`_
  - [ ] 2.3 `make key` refuses a player name with `--`; the alert check's list of players leaves league keys out.
    - _Requirements: R1.2_
    - _Test: `tests/unit/online/test_keys_names.py`; `tests/unit/leagues/test_players.py`_

- [ ] 3. Every answer is for one league
  - Branch: `feat/lg-3-answers` · Depends on: 2 · ADRs: none
  - [ ] 3.1 `compare_players`, `player_outlook`, `best_lineup`, `match_card` and `review_round` take `league`; with
    several leagues and none named, or a name the player doesn't have, they return `league` with the names and no
    number; a league-mate's team is looked for in the chosen league; the overview and `collect` don't change.
    - _Requirements: R3.1, R3.2, R3.3, R3.4, R3.6, R3.7_
    - _Test: **P3** `tests/property/leagues/test_which_answers.py`; **AT-3**
      `tests/acceptance/leagues/test_at3_one_league.py`_
  - [ ] 3.2 With several active leagues each answer names its league; the new fields are left out when unset, so every
    answer of a player with one league is unchanged.
    - _Requirements: R3.5, R5.2_
    - _Test: **AT-6** `tests/acceptance/leagues/test_at6_unchanged.py`, and the answers tool on a copy of the owner's
      home: every recorded answer equal_

- [ ] 4. Reviews, records and alerts for each league
  - Branch: `feat/lg-4-reviews-alerts` · Depends on: 2 · ADRs: none
  - [ ] 4.1 Reviews, season records and overrides by league key: a review reads its league's lineup and advice; each
    league's override counts once.
    - _Requirements: R4.1, R4.2, R4.5_
    - _Test: **AT-5** `tests/acceptance/leagues/test_at5_reviews.py`_
  - [ ] 4.2 The alert check covers each active league of each player, isolates a failing one, and names the league in
    the e-mail when there are several; the Mac's `fantadamus alerts` the same.
    - _Requirements: R4.3, R4.4_
    - _Test: **AT-4** `tests/integration/leagues/test_at4_alerts.py` (`moto`, SNS)_

- [ ] 5. The friend's first league back
  - Branch: `feat/lg-5-restore` · Depends on: 2, 3, 4 · ADRs: none
  - [ ] 5.1 `scripts/tools/restore_league.py`: a dry run by default, counts only; with `--write`, the second league
    under its own key, the first one back under the friend's, the index with both names.
    - _Requirements: R5.3, R5.4_
    - _Test: `tests/unit/leagues/test_restore.py` (`moto`: both leagues afterwards, nothing deleted, a second run
      changes nothing)_
  - [ ] 5.2 **Owner:** the friend's agreement and the two names; approve the plan of `make deploy` for tasks 2 to 4;
    the agent then runs the restore, before 19 January 2027.
    - _Requirements: R5.3, R7.3_
    - _Test: **AT-7** both leagues online by counts, and a lineup from each, noted in the report_

- [ ] 6. The guides, the report and the sign-off
  - Branch: `docs/lg-6-report` · Depends on: 3, 4, 5 · ADRs: none
  - [ ] 6.1 The setup guide's "Several leagues", the league profile's note, and the checks on the tools' descriptions,
    the prompt's budget, the dependencies and the plan's snapshot.
    - _Requirements: R6.1, R6.2, R6.3, R7.2_
    - _Test: **AT-8** `tests/acceptance/leagues/test_at8_docs.py`_
  - [ ] 6.2 The spec's report: what was built, the deploys in their order, the restore by counts, the answers compared.
    - _Requirements: R7.1, R7.3_
    - _Test: **AT-9** the report_
  - [ ] 6.3 **Owner:** sign the spec off.
    - _Requirements: all_
    - _Test: the report_
