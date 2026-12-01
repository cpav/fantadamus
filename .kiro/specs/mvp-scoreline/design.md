# Design Document: `mvp-scoreline` (after Phase 2, before Phase 3)

Status: **Approved by the owner, 2026-12-01**, with its three open points ("Approve all three") · From the approved [requirements](requirements.md) (2026-12-01, all
three recommendations)

## Overview

A player's expected vote follows the goals his match is expected to bring for and against, measured from how his club
usually does, at values fitted for his role. The keepers' formula (method §A6) already works this way, and the outfield
roles take the same shape: his average net of his club's usual goals, shrunk toward the baseline as today, then this
match's expected goals.

The simulation draws one score per match already. Each starter's vote now follows it, and his own noise is trimmed so
that his spread stays at today's. The values are fitted from the ratings page, which also gives each match's final score
and each player's goals. They are checked one round at a time, and land only when the owner approves them.

Until then, every value is 0 and `FIXTURE_EFFECT` stays at 0.3, so every number stays as it is.

## What it builds on

- **The expected vote** (`engine/outfield.py`): `expected_vote(rated, average, p_win, p_loss)` is
  `6.0 + n/(n + 10) × (MV − 6.0) + 0.3 × (P(win) − P(loss))`. `OutfieldInputs` already carries:
  - `team_xg` and `opponent_xg`;
  - `club_goals_per_match` (the table's goals for, over matches played);
  - `p_win` and `p_loss`.

  `Advisor.model_inputs` builds them from the facts at the answer's time. The calibration builds them at each kickoff
  (`mcp/calibrate.py`, `_score_match`).
- **The keepers' formula** (`engine/keepers.py`):
  - The prior is `6.0 + KEEPER_BETA × L`, with L the league's goals per match.
  - His own figure is `MV + KEEPER_BETA × his goals conceded per rated game`.
  - His skill is the prior plus `n/(n + 9)` of his own figure less the prior.
  - His expected vote is his skill less `KEEPER_BETA × the opponent's xG`.

  `KeeperInputs` carries `league_goals_per_match`.
- **The simulation** (`engine/simulate.py`, `draw_marked`):
  - It draws each match's score as two Poisson counts.
  - It hands goals and assists to the starters of each side.
  - It gives each outfield starter `lowered_vote + gauss(0, VOTE_NOISE) + GOAL_VOTE_LIFT × his goals`, and each
    keeper `skill − KEEPER_BETA × conceded + gauss(0, KEEPER_VOTE_NOISE)`.
  - `lowered_vote` is the expected vote less what his expected goals add back, so that his mean doesn't move.
  - The formula rules read the same votes, through `Mark`.
- **The ratings page** (`web/readers/fco_ratings.py`, `contracts/xy/ratings.py` 1.0.0, `domains/ratings/silver.py`):
  - Each match is a `div.tab-pane` with a header and each club's starters and bench.
  - Each player row gives the three desks' ratings, and when he came on or off.
  - `Collector.collect_ratings(round)` reads one round's page.
  - The calibration reads it when a round is scored and none of its ratings is stored (`_read_ratings`).
- **The proposal** (`domains/recalibration.py`, `engine/recalibrate.py`):
  - `Rate` holds a value with its sample and 90% interval.
  - `Fold` and `Check` hold the held-out checks, scored by Brier.
  - `propose` builds the `Proposal`, and `waiting` lists what waits.
  - `FIXTURE_EFFECT`, `KEEPER_BETA` and `VOTE_NOISE` wait there for 1,500 rated players (`MINIMUM_SAMPLE["ratings"]`).
- **What a saved copy of the ratings page shows** (round 11):
  - The score is in `p.prb-incontro__punteggio`, as `2<span>:</span>2`, beside `p.prb-incontro__stato--chiusa`
    ("Terminata").
  - Each event is a mark in the player's `prb-bonus` cell, with its meaning in `data-original-title`. Examples: "1 Goal
    Segnato su Azione", "1 Rigore Segnato", "2 Goal Subiti", "Autorete", "Goal della Vittoria".
  - The icon's class alone can mislead: `fantaicon-2-goal` is a keeper's "2 Goal Subiti".
  - The ten scores on that page match the ten worked out from the keepers' rows.

## Components

### C1. The values (`engine/constants.py`, `engine/outfield.py`; R1.3, R1.5)

- **Six constants, all `0.0`:**
  - `CONCEDED_VOTE_D`, `CONCEDED_VOTE_C` and `CONCEDED_VOTE_A`: what each goal his team concedes takes from a defender's,
    midfielder's or forward's vote.
  - `SCORED_VOTE_D`, `SCORED_VOTE_C` and `SCORED_VOTE_A`: what each goal his team scores adds, beyond his own goals'
    lift.
  - They are flat floats, so that the proposal's machinery takes them as it takes every other value.
- **`KEEPER_BETA`** keeps its 0.35 and its meaning for keepers.
- **`FIXTURE_EFFECT`** stays 0.3.
- **`scoreline_values(role) -> tuple[float, float]`**, beside `cameo_share`: the conceded and scored values of his Classic
  role. They are read when it's called, so that a recalibration or a test sets them in one place, as `cameo_share` does.
  A keeper's are `(KEEPER_BETA, 0.0)`.

### C2. The expected vote follows the expected score (`engine/outfield.py`, `engine/keepers.py`, `mcp/advisor.py`; R1.1, R1.2, R1.4)

- **New inputs.** `OutfieldInputs` gains:
  - `club_conceded_per_match: float | None = None`, from the table's goals against over matches played;
  - `league_goals_per_match: float = LEAGUE_GOALS_PER_MATCH`, the same figure keepers get.

  `Advisor.model_inputs` passes both, as it does for keepers. The defaults keep every existing caller and test as they
  are.
- **The formula.** With c and s his role's values, L the league's goals per match, A and F his club's usual goals
  against and for, a and f the match's expected goals against and for, and w = n/(n + 10):

  ```text
  prior   = 6.0 + c × L − s × L                  an average player, club and match
  own     = MV + c × A − s × F                   his average with his club's usual goals taken out
  skill   = prior + w × (own − prior)            shrunk as today
  vote    = skill − c × a + s × f + FIXTURE_EFFECT × (P(win) − P(loss))     only where c = s = 0
  ```

  - **A role whose values are set drops the fixture term**; a role whose values are 0 keeps it at 0.3 (the owner's
    amendment, 2026-12-01). `outfield.fixture_effect(role)` gives it, read when it's called.

  - With c = s = 0 it is today's formula, exactly.
  - With a long record it is `MV − c × (a − A) + s × (f − F)`: this match measured from his club's usual.
  - With no record it is `6.0 − c × (a − L) + s × (f − L)`: measured from the league's average.
  - A club's usual that isn't known counts as the league's, and a missing opponent's xG as L.
- **What the answer shows.** `expected_vote` returns the vote and its scoreline term, the vote less
  `6.0 + w × (MV − 6.0)` less the `FIXTURE_EFFECT` part. `OutfieldValue` gains `scoreline: float`.
- **Keepers.** Their numbers are unchanged. `KeeperValue` gains `scoreline: float`, the same split of the keeper's vote:
  `−KEEPER_BETA × ((a − L) − w × (g − L))`, with w = n/(n + 9) and g his goals conceded per rated game. So a keeper
  comparison shows it alike.
- **Nothing else in a player's value changes:** bonuses, cards, cameos and the chances that he plays (R1.2).

### C3. The simulation's votes follow the drawn score (`engine/simulate.py`; R2)

- **New fields.** `Outfielder` gains `conceded_vote` and `scored_vote` (his role's c and s) and `vote_noise` (his own
  noise).
- **Built so his mean doesn't move.** `outfield_player` sets:
  - `lowered_vote = expected_vote − GOAL_VOTE_LIFT × e_goals + c × a − s × f`;
  - `vote_noise = √max(VOTE_NOISE² − c² × a − s² × f, 0)`. Each side's goals are a Poisson count, so the score's share
    of his spread is `c² × a + s² × f`.
- **In each drawn round,** a starter's vote is `lowered_vote + gauss(0, vote_noise) + GOAL_VOTE_LIFT × his goals −
  c × his side's conceded + s × his side's scored`. `outfield_points` and `_outfield_vote` take the two counts, and the
  marks the formula rules read get the same vote.
- **With c = s = 0** the vote and the random numbers drawn are today's, in the same order, so every score is too (R2.3).
- **Unchanged:** a keeper's vote, which already follows the score, and a player without a match, who takes no term.
- **Cost:** two products a starter a round, and a square root once a player: well inside `mvp-store`'s budgets (R2.4).

### C4. The score and each player's goals from the ratings page (`contracts/xy/ratings.py`, `web/readers/fco_ratings.py`, `domains/ratings/silver.py`, ADR-0007; R3.1)

- **`RatingsPayload` 1.1.0,** with its changelog entry:
  - `MatchRatings` gains `home_goals` and `away_goals`, `int | None` from 0 to 15. Both are given, or neither: the
    page's final score, once it says the match is over.
  - `PlayerRatings` gains `goals: int | None = None`. It is None in a payload read before 1.1.0, and 0 when he scored
    none.
- **The reader:**
  - It reads the score from `p.prb-incontro__punteggio` only beside `p.prb-incontro__stato--chiusa`.
  - It reads a player's goals from his `prb-bonus` marks by their titles. The goals are the sum of n over the titles
    `^(\d+) Goal Segnat` and `^(\d+) Rigor[ei] Segnat`. Every other mark counts nothing, a keeper's "Goal Subiti" among
    them.
  - A match whose score can't be read keeps its ratings, with no score and a problem noted.
- **Silver.** `MatchRatingRow` gains `goals`, `home_goals` and `away_goals`, and `MATCH_RATINGS`'s rows version goes up
  by one. So the next store rebuilds the table from bronze, as `mvp-store` does for any domain whose rows changed.
- **ADR-0007's row** for the page gains "each match's final score and each player's goals, from its marks", dated and
  marked as this slice's amendment. It is approved with this design.

### C5. The rounds already played, read once more (`cli/__main__.py`, `web/collector.py`; R3.2)

- **`fantadamus collect --scores`** reads `collect_ratings(round)` once for each round in the ratings table with a match
  whose score isn't stored, oldest first. It goes at the fetcher's pace (one request a second per host), and logs each
  run to the collection log like any other. It prints what it stored, and reads nothing for a round that has its scores.
- **It runs only when asked,** never on the schedule. The schedule's morning read of the round just played now stores the
  score too, so later rounds need nothing.

### C6. The fit (`engine/recalibrate.py`; R3.3)

- **The rows.** `scoreline_rows(match_ratings) -> list[ScoreRow]` takes the Fantacalcio.it desk's rating of every
  starter (`came_on` False, a rating given) whose match has its score. Each row carries his role, his club, the name the
  page gives him, his club's goals conceded and scored, and his goals. The newest read of each round's page counts.
- **`scoreline_fit(rows) -> list[Slope]`,** for each outfield role:
  - It takes y = rating − `GOAL_VOTE_LIFT` × his goals, and regresses it on goals conceded and goals scored.
  - It works within each player's own matches (each one's means taken out), keyed by club and name, so a club's strength
    isn't taken for the score's effect. A player with one start adds nothing.
  - It gives `CONCEDED_VOTE_r` = −(the conceded coefficient) and `SCORED_VOTE_r` = the scored one.
  - For keepers, y is the rating on goals conceded alone, which gives `KEEPER_BETA`.
- **`Slope`** is a value with its starts, its players and its 90% interval (± 1.645 standard errors). A role with fewer
  than two players with two starts gives none, with the reason.

### C7. The checks and the proposal (`domains/recalibration.py`, `mcp/calibrate.py`, `cli`; R3.4, R3.5)

- **Held out by round, after the fact.**
  - For each round, the values are fitted on the other rounds.
  - On the held-out round, each starter with a start in the others is scored twice: his adjusted rating less his mean in
    the other rounds, against the values times his conceded and scored less his means there, and against 0.
  - `RatingFold(held_out, before, after, count)` keeps both mean squared errors.
  - A role's two values are checked together, as one `Check`.
- **Before kickoff, against today's `FIXTURE_EFFECT`.**
  - `Calibrator.kickoff_votes(round)` rebuilds, for each starter in the round's set with the league's rating, his model
    inputs at his match's kickoff from stored facts, as `_score_match` does, and reads no page. It returns his rating,
    today's expected vote and the new one's inputs.
  - On each such round, today's expected vote and the new one (with the values fitted without that round, and without
    the fixture term) are scored by mean squared error for each outfield role's starters on their own, as a
    `RatingFold` named "before kickoff, round n" in that role's check (the owner's amendment, 2026-12-01).
  - These are the rounds whose sets hold ratings and whose matches had odds: 12 and 13 today.
- **When a value is proposed.**
  - With 1,500 rated players whose score is known (all roles, `MINIMUM_SAMPLE["ratings"]`).
  - Only if every fold improves, held out and before kickoff.
  - A role whose values fail their check is proposed at 0, saying why, and keeps the fixture term.
- **The proposal** lists each outfield role's two values with their intervals and checks, its before-kickoff folds
  among them; `FIXTURE_EFFECT` stays 0.3 for the roles whose values are 0. `KEEPER_BETA` is listed on its own, with its
  check. `waiting` drops `FIXTURE_EFFECT` and `KEEPER_BETA` from the ratings' wait, and `fantadamus recalibrate`
  passes `kickoff_votes` for every scored round. It changes nothing (`mvp-recalibrate` R8).

### C8. The answers (`engine/outfield.py`, `mcp/advisor.py`, `domains/cards.py`, the tools' descriptions; R4)

- **Comparisons and outlooks.** `PlayerAnswer` gains `club_scored_per_match` and `club_conceded_per_match`, from the
  table. With `value.scoreline`, `team_xg` and `opponent_xg`, the answer can say "fixture: −0.27 on his rating: his
  club usually concedes 1.0 and is expected to concede 1.7". The `compare_players` and `player_outlook` descriptions
  each get one sentence on it. The agent prompt doesn't change (R4.4).
- **The flip.** `outfield.compare` gains `flip_opponent_xg`: the leader's opponent's xG above which the order changes,
  searched with `rank.flip` up to `XG_RANGE[1]`, as keepers' is.
  - It is searched only when his role's conceded value isn't 0, so that with the values at 0 every answer is today's.
  - The team's xG flip now moves the vote too, through the scored value.
  - `Flip.opponent_xg_above` carries it for outfield players as it does for keepers.
- **The card.** Its `Side` gains `defence_scoreline: float | None`: the term for a regular defender of that side,
  `−c_D × (a − A) + s_D × (f − F)`, once a side. It adds about 50 bytes a card. The card budget tests (under 15,000
  bytes) keep guarding it.
- **The lineup's answer** keeps its shape (R4.1).

### C9. Approval, what it moves, the docs (`tests/conftest.py`, `docs/`; R3.5, R3.6, R5.2, R5.3)

- **The `start_values` fixture** sets `FIXTURE_EFFECT` back to 0.3, the six values to 0 and `KEEPER_BETA` to 0.35, for
  the tests worked out by hand.
- **Approved values** land as `mvp-cameos`' did: the constants, an entry in the calibration log, and the fixture. They
  merge between one round's last match and the next round's alert window, which the task's report says. A role whose
  values are approved drops the fixture term; `FIXTURE_EFFECT` stays 0.3 for the others.
- **What it moves:** the last scored round's stored facts at its lock, replayed with the approved values: the owner's
  lineup and the round's cards, counts and averages only.
- **The docs:**
  - Method §A4 (the expected vote), §A6 (`KEEPER_BETA` fitted) and §A7 (the vote follows the drawn score).
  - `answer-formats.md`: the fixture line, and the card's defence line.
  - The constants' comments and the calibration log.
  - Once values are approved, `product.md`'s "±0.15".
- **R5.3:** `python -m tests.real_lake --compare` on a copy of the owner's lake, with the values at 0. Every answer is
  identical except the new fields, which hold 0 and the table's figures (open point 1).

## Error handling

- **A match without odds:** the regressed form's xG, as today. The term follows it, and the answer's note already says
  where the xG came from.
- **A club not in the table:** its usual counts as the league's, so the term is measured from the league's average.
- **A page whose match isn't over, or whose score can't be read:** no score. Its rows stay out of the fit, and
  `--scores` reads it again only when asked.
- **A very high expected score against:** the score's share can pass `VOTE_NOISE`². His own noise is then 0, and his
  spread a little above today's. A test names the point where this happens.

## Correctness properties

| # | Property | Requirement |
|---|---|---|
| P1 | With the six values at 0, the expected vote equals today's formula for any inputs, and the scoreline term is 0 | R1.5 |
| P2 | For any values and inputs, the vote tends to `MV − c × (a − A) + s × (f − F)` as n grows, and is `6.0 − c × (a − L) + s × (f − L)` at n = 0 (both with the `FIXTURE_EFFECT` part) | R1.1 |
| P3 | For any inputs, `lowered_vote + GOAL_VOTE_LIFT × e_goals − c × a + s × f` equals the expected vote, and `vote_noise² + c² × a + s² × f` equals `VOTE_NOISE²` unless clamped | R2.1, R2.2 |
| P4 | The fit on ratings made without noise from known values and player effects gives those values back | R3.3 |
| P5 | For any score and marks rendered into a synthetic page, the reader returns them, and no keeper's goals-conceded mark ever counts as a goal | R3.1 |
| P6 | A held-out fold never fits on its held-out round's rows | R3.4 |

## Testing strategy

- **Unit, by hand:**
  - the expected vote at two fixtures, a long and an empty record (AT-1);
  - `scoreline_values` by role, keepers included (AT-2);
  - the reader on synthetic pages built like the saved one: a score, no score, a penalty, a brace, a keeper's goals
    conceded (AT-4);
  - `--scores` with a scripted fetcher (AT-5);
  - the fit on invented rows (AT-6).
- **Property:** P1 to P6, pure, in `tests/property/scoreline/`.
- **Acceptance:**
  - **AT-3:** the simulation. Draws recorded with today's code before the change come back the same with the values
    at 0. With the values set, one club's defenders move together and opposite sides apart, and the budgets hold.
  - **AT-7:** the proposal from a copy of stored facts.
  - **AT-8:** the answers through the tools.
  - **AT-9:** the owner's lake with the values at 0.
- **Earlier tests that change:**
  - `mvp-recalibrate` AT-5's test of what waits (`test_checks.py::test_at5_what_waits`): `FIXTURE_EFFECT` and
    `KEEPER_BETA` leave the ratings' wait for this slice's proposal (open point 3).
  - The contract's schema snapshot, with the version bump.
  - Any test that writes out an answer's whole JSON gains the new fields. No number in them moves.
- **Mutation:** `make mutate ONLY=…` on `scoreline_values`, the new `expected_vote`, the fit and the checks.

## Cost

- **$0:** no dependency, service or account.
- **Pages:** 13 requests once, for `--scores`, then nothing beyond the schedule's existing reads.
- **Time:** a proposal takes about two seconds more, for the before-kickoff check.

## Build order (input to tasks.md)

1. The values and the expected vote (C1, C2): AT-1, AT-2, P1, P2, and AT-9's first run. No number moves.
2. The simulation (C3): AT-3, P3.
3. The ratings page's score and goals, and the rounds read again (C4, C5): AT-4, AT-5, P5. Then, on the owner's
   approved go-ahead, `fantadamus collect --scores` from the owner's checkout.
4. The fit, the checks and the proposal (C6, C7): AT-6, P4, P6.
5. The answers (C8): AT-8.
6. The real proposal, the owner's approval, the approved set between rounds, what it moves, the docs, a mutation run
   and the report (C9): AT-7, AT-9.

Tasks 1 to 5 move no number. They merge once round 14's deadline has passed (Friday 4 December, 20:45), so that round 14
is answered on today's code with the approved cameo share. Task 6's values come for round 15 at the earliest.
Amended by the owner on 2026-12-01: every task merged on 1 December, and the defenders' values land before round 14's
alert window (Thursday 3 December, 20:45 Rome).

## Open points for the owner

All three approved with the design on 2026-12-01, as recommended ("Approve all three").

1. **R5.3's "identical".** The comparison leaves out the new fields: `scoreline`, the club's usual goals and
   `defence_scoreline`. Until values are approved they hold 0 and the table's figures, and every other byte is compared.
   Recommendation: yes.
2. **What is approved together.** The outfield values are approved as one set, with `FIXTURE_EFFECT` going to 0 in the
   same change. A role whose values fail their check gets 0 in the set, with the reason, and the before-kickoff check
   decides whether the set beats today's term. `KEEPER_BETA` is approved on its own. Recommendation: yes.
   **Amended by the owner on 2026-12-01**, after task 6.1's proposal: each role is approved on its own, checked before
   kickoff on its own, and a role whose values are approved drops the fixture term. The owner approved the defenders'
   values only, landing for round 14 (requirements, "Amendment, 2026-12-01").
3. **An earlier test that changes.** `mvp-recalibrate` AT-5 lists what waits. `FIXTURE_EFFECT` and `KEEPER_BETA` leave
   the ratings' wait, because this slice fits them. Approving this design approves that change, as `mvp-cameos` did with
   its own. Recommendation: yes.
