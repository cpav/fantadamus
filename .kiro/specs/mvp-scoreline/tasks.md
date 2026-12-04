# Implementation Plan: `mvp-scoreline` (after Phase 2, before Phase 3)

Status: **Approved by the owner, 2026-12-01** · From the approved [requirements](requirements.md) and the
[design](design.md)

## How to read and run these tasks

- **One top-level task = one branch = one pull request**, named `<type>/sl-<n>-<slug>`. Sub-tasks are the steps inside
  it, each with its own test, written first and seen failing (red → green).
- **Before a task**, run `make task-check TASK=<n> SPEC=mvp-scoreline`. Task 1's branch makes this spec the default
  (`CURRENT_SPEC` in `scripts/checks/task_check.py`, and `CLAUDE.md`).
- **Work in a worktree, never in `~/Documents/fantadamus`:** the owner's schedule runs from that folder on `main`.
- **Tests for this spec** live in a `scoreline/` folder in each test layer.
- **No number moves until the owner approves values** (task 6). Tasks 1 to 5 merge once round 14's deadline has passed
  (Friday 4 December, 20:45 Rome). Earlier tests change only as the design lists them.
- **The owner's lake is only ever read as a copy**, from here. A report gives counts and averages only.

## Tasks

- [x] 1. The values and the expected vote
  - Branch: `feat/sl-1-expected-vote` · Depends on: none · ADRs: none
  - [x] 1.1 This spec becomes the current one. The six values at 0 and `scoreline_values(role)`, reading them when
    called.
    - _Requirements: R1.3, R1.5_
    - _Test: `tests/unit/scoreline/test_values.py::test_each_role_gets_its_values`, `::test_a_keeper_gets_keeper_beta`,
      `::test_the_values_start_at_0`; **AT-2** `tests/acceptance/scoreline/test_values.py::test_at2_each_role_and_keepers`;
      `tests/acceptance/recalibrate/test_checks.py::test_at5_what_waits` (the six values wait until task 4 fits them:
      an earlier acceptance test, changed as the design's open point 3 approved);
      `tests/unit/checks/test_task_check.py::test_default_is_the_current_spec` (the current spec's name)_
  - [x] 1.2 `expected_vote` takes the club's usual goals, the match's expected goals and the league's average, and gives
    the vote and its scoreline term. `OutfieldValue.scoreline`; `KeeperValue.scoreline`, its numbers unchanged.
    - _Requirements: R1.1, R1.2, R1.4_
    - _Test: **AT-1** `tests/acceptance/scoreline/test_vote.py::test_at1_a_defender_at_two_fixtures`,
      `::test_at1_today_with_the_values_at_0`; `tests/property/scoreline/test_vote.py::test_p1_the_values_at_0_change_nothing`,
      `::test_p2_from_his_club_and_from_the_league`_
  - [x] 1.3 `Advisor.model_inputs` and the calibration pass the club's goals against and the league's average. On a copy
    of the owner's lake every answer is identical, except the new fields at 0.
    - _Requirements: R1.1, R5.3_
    - _Test: `tests/unit/scoreline/test_vote.py::test_model_inputs_carry_the_clubs_usual`; **AT-9**
      `python -m tests.real_lake --compare`, from here_
    - 2026-12-01, the lake as it stood that day: 78 answers recorded with `main`'s code, then asked again with this
      task's. 37 are identical. In 28, only new fields at 0 differ. In 13, the only change is a keeper's new term, which
      splits the vote he already had, so it isn't 0. The comparison classes this slice's new fields by name (the
      design's open point 1): `python -m tests.real_lake --compare --fields` exits 0.
    - Built as: `expected_vote` still returns the vote, with the term passed in, and `scoreline_term` gives the term.
      So the earlier callers and hand-worked tests stay as they are.

- [x] 2. The simulation's votes follow the drawn score
  - Branch: `feat/sl-2-simulated-votes` · Depends on: 1 · ADRs: none
  - [x] 2.1 Before any change, record the scores a seeded simulation draws today, so the test can see that nothing
    moves.
    - _Requirements: R2.3_
    - _Test: **AT-3** `tests/acceptance/scoreline/test_simulation.py::test_at3_today_with_the_values_at_0`_
    - Recorded on 2026-12-01 with task 1's code: every score and mark of 400 seeded rounds of a seven-player lineup,
      under the `start_values` fixture, each number rounded to six decimals, hashed to `8f7082f578b2f700`. The
      maths library's last bit differs between macOS and Linux, so the first, unrounded digest failed on CI. The
      same hash comes back with this task's code, on both. With no value set, a starter's own noise is
      `VOTE_NOISE` itself, not the square root of its square.
  - [x] 2.2 `Outfielder` gains `conceded_vote`, `scored_vote` and `vote_noise`. The vote follows the drawn score and
    the marks read it.
    - _Requirements: R2.1, R2.2_
    - _Test: **AT-3** `::test_at3_one_defence_moves_together`, `::test_at3_two_sides_move_apart`,
      `::test_at3_each_spread_kept`; `tests/property/scoreline/test_simulation.py::test_p3_mean_and_spread_kept`;
      `tests/unit/scoreline/test_simulation.py::test_the_noise_is_clamped_at_0`_
  - [x] 2.3 The season-size budgets hold.
    - _Requirements: R2.4_
    - _Test: the budget tests of `tests/acceptance/store/` (AT-5 of `mvp-store`), unchanged_

- [x] 3. The score and each player's goals from the ratings page
  - Branch: `feat/sl-3-scores` · Depends on: none · ADRs: ADR-0007 (amended with this design)
  - [x] 3.1 `RatingsPayload` 1.1.0 with its changelog entry. The reader reads the score and each player's goals from the
    marks' titles. `MatchRatingRow` gains the three columns, and the rows version goes up.
    - _Requirements: R3.1_
    - _Test: **AT-4** `tests/acceptance/scoreline/test_page.py::test_at4_score_and_goals`,
      `::test_at4_a_match_not_over`, `::test_at4_a_keepers_goals_conceded_dont_count`;
      `tests/property/scoreline/test_page.py::test_p5_marks_read_back`;
      `tests/contract/ratings/` on the synthetic pages_
    - Built as: the contract tests are `tests/acceptance/scoreline/test_page.py::test_at4_a_score_needs_both_sides`
      and the schema snapshot, through `scripts.checks.contracts`. The synthetic page (`tests/sources_pages.py`)
      gains a score per match and each player's marks. A score that can't be read on a page that says the match
      is over is noted as a problem.
    - Earlier tests that change with the version: `tests/contract/test_sources_contracts.py::test_ratings_payload`
      names 1.1.0, and the season the budget tests time (`tests/season.py`) gives its ratings rows the three new
      columns.
  - [x] 3.2 `fantadamus collect --scores` reads each round's page once if a match in it lacks its score, at the
    collector's pace, and logs each run.
    - _Requirements: R3.2_
    - _Test: **AT-5** `tests/acceptance/scoreline/test_scores.py::test_at5_each_round_once`,
      `::test_at5_nothing_when_every_score_is_stored`, `::test_at5_politely`_
  - [x] 3.3 **Owner:** once task 3 is merged, run `fantadamus collect --scores` from the owner's checkout. The owner
    gave the go-ahead with decision 1.
    - _Requirements: R3.2_
    - _Test: the collection log's runs, counts only, in the task report_
    - 2026-12-01, on the owner's word ("merge everything and complete the rest of the tasks with the data
      available"), from the owner's checkout at e2e3385. Rounds 1 to 13 were read once each in 15 seconds, and
      every one stored. All 130 matches now have their score, and 2,844 starters have the league's rating and their
      match's score. The players' marked goals come to 386 of the scores' 401: the rest are own goals.

- [x] 4. The fit, the checks and the proposal
  - Branch: `feat/sl-4-fit` · Depends on: 1, 3 · ADRs: none
  - [x] 4.1 `scoreline_rows` and `scoreline_fit`: each role's values within its players' own matches, with their
    starts, players and intervals.
    - _Requirements: R3.3_
    - _Test: **AT-6** `tests/acceptance/scoreline/test_fit.py::test_at6_values_by_hand`,
      `::test_at6_a_role_too_small_to_fit`; `tests/property/scoreline/test_fit.py::test_p4_known_values_come_back`_
  - [x] 4.2 The checks: held out by round after the fact, and before kickoff against today's `FIXTURE_EFFECT` through
    `Calibrator.kickoff_votes`. The minimum is 1,500 rated players whose score is known.
    - _Requirements: R3.4_
    - _Test: **AT-6** `::test_at6_held_out_by_round`, `::test_at6_before_kickoff_against_today`,
      `::test_at6_below_the_minimum`; `tests/property/scoreline/test_fit.py::test_p6_never_fitted_on_what_it_scores`_
  - [x] 4.3 The proposal lists the set and `KEEPER_BETA`, and changes nothing. `FIXTURE_EFFECT` and `KEEPER_BETA` leave
    the ratings' wait.
    - _Requirements: R3.5_
    - _Test: **AT-7** `tests/acceptance/scoreline/test_proposal.py::test_at7_the_set_and_keeper_beta_listed`; the changed
      `tests/acceptance/recalibrate/test_checks.py::test_at5_what_waits` (the design's open point 3);
      `tests/acceptance/scoreline/test_kickoff.py::test_at7_kickoff_votes_from_stored_facts`_
    - Built as:
      - `ScoreRow`, `Slope` and the fit are in `engine/recalibrate.py`; `scoreline_rows`, the checks and the
        proposal's section are in `domains/recalibration.py`, so the domain's silver rows stay out of the engine.
      - The check before kickoff takes each rated starter of a scored round from `Calibrator.kickoff_votes`,
        which reads no page.
      - Every held-out round must improve, as `mvp-recalibrate` R6 asks. On invented data that takes about 60
        players a role, which is why AT-6's values are set apart from today's.
      - The invented ratings' noise is drawn from a hash, not `random`, so no new suppression was needed.

- [x] 5. The answers show it
  - Branch: `feat/sl-5-answers` · Depends on: 1 · ADRs: none
  - [x] 5.1 Comparisons and outlooks carry `value.scoreline` and the club's usual goals, and the two tools'
    descriptions say how to show them. The agent prompt is unchanged.
    - _Requirements: R4.1, R4.4_
    - _Test: **AT-8** `tests/acceptance/scoreline/test_answers.py::test_at8_the_fixture_line`,
      `::test_at8_the_prompt_unchanged`, `::test_at8_the_lineup_keeps_its_shape`_
  - [x] 5.2 The flip on the opponent's expected goals for outfield players, searched when his role's conceded value
    isn't 0, and the team's xG flip moving the vote.
    - _Requirements: R4.2_
    - _Test: **AT-8** `::test_at8_the_flip_moves_the_match`, `::test_at8_no_flip_with_the_values_at_0`_
  - [x] 5.3 The card's `defence_scoreline`, once a side, within 15 KB.
    - _Requirements: R4.3_
    - _Test: **AT-8** `::test_at8_the_card_shows_each_defence`; the card budget tests in `tests/acceptance/cards/`_
    - 2026-12-01, on the copy of the owner's lake recorded in task 1, every answer asked again with this task's
      code. 29 are identical. In 36, only new fields at 0 differ. In 41, the only changes are this slice's new
      fields: the club's usual goals from the table, and the keepers' terms. `--compare --fields` exits 0.

- [x] 6. The real proposal, the approved set and this slice's sign-off
  - Branch: `feat/sl-6-approved` · Depends on: 2, 4, 5 · ADRs: none
  - [x] 6.1 `fantadamus recalibrate` from stored facts only, on a copy: the set and `KEEPER_BETA`, with their evidence
    and checks.
    - _Requirements: R3.5_
    - _Test: the real proposal from here, counts only, in the task report_
    - 2026-12-01, on a copy of the owner's lake, rounds 1 to 13, 2,844 rated starters with their match's score:
      defenders 0.310 and 0.112, better in all 13 held-out rounds and before kickoff in rounds 12 and 13; midfielders
      0.178 each way, better held out, not before kickoff; forwards and `KEEPER_BETA` (0.133) fail held out.
  - [x] 6.2 **Owner:** read the proposal and approve or turn down the set and `KEEPER_BETA`.
    - _Requirements: R3.5_
    - _Test: **AT-7**, recorded in the slice report_
    - Approved by the owner on 2026-12-01: the defenders' values only, landing for round 14 (the amendment).
  - [x] 6.3 The approved values in `engine/constants.py`, the calibration log entry and the `start_values` fixture. A role
    whose values are approved drops the fixture term (`outfield.fixture_effect`), and the proposal checks each role
    before kickoff on its own (the owner's amendment, 2026-12-01). Merged between one round's last match and the next
    round's alert window: before round 14's, Thursday 3 December, 20:45 Rome. That window was missed, and on 4 December
    the owner chose to land them that morning anyway (the requirements' amendment).
    - _Requirements: R1.5, R3.5_
    - _Test: **AT-7** `tests/acceptance/scoreline/test_proposal.py::test_at7_the_log_has_the_values`;
      `tests/unit/scoreline/test_values.py::test_the_values_start_at_0`, on the fixture;
      `tests/unit/scoreline/test_values.py::test_a_role_with_values_drops_the_fixture_term`;
      `tests/acceptance/scoreline/test_fit.py::test_at6_each_role_before_kickoff_on_its_own`,
      `::test_at6_before_kickoff_never_fitted_on_its_round`;
      `tests/unit/scoreline/test_values.py::test_a_defenders_value_follows_the_score_not_the_odds`_
  - [x] 6.4 What the values move on the last scored round's stored facts at its lock: the owner's lineup and the round's
    cards, counts and averages only.
    - _Requirements: R3.6_
    - _Test: **AT-7** `tests/acceptance/scoreline/test_proposal.py::test_at7_what_it_moves`_
  - [x] 6.5 Method §A4, §A6 and §A7, `answer-formats.md`, the constants' comments and `product.md`'s figure; no new
    dependency; a mutation run on the changed functions; the slice report.
    - _Requirements: R5.1, R5.2_
    - _Test: **AT-9** `tests/acceptance/scoreline/test_docs.py::test_at9_no_new_dependency`,
      `::test_at9_the_method_has_the_values`, `::test_at9_the_answers_say_it`_
    - `make mutate` stops on pytest 9.2 (`mutmut` 3.7 reads `_nodeid`), so the changed functions were broken by hand:
      10 faults, all caught after four tests were added. The slice report is `docs/reports/slice-mvp-scoreline.md`.
  - [x] 6.6 **Owner:** sign the slice off. Signed off on 2026-12-04 ("Sign it off").
    - _Requirements: all_
    - _Test: the slice report_
