# Requirements Document: `mvp-scoreline` (after Phase 2, before Phase 3)

Status: **Approved by the owner, 2026-12-01**, with all three recommendations · Workflow: requirements-first · Depends on: `mvp-next-round` (signed
off 2026-11-26), `mvp-cameos` (the last slice that changed the numbers, signed off 2026-11-25) · Abbreviation: `sl` ·
Research: on 2026-12-01, a copy of the owner's lake, the code on `main` and a saved copy of the approved ratings page:
the calibration sets of rounds 12 and 13, each club's goals against from its keepers' rows, and the odds held before
each kickoff. The figures below are counts and averages; no names.

## Introduction

How well a player's match is expected to go reaches his expected score in two ways. The bonuses come from his team's
expected goals, fitted from the odds (method §A4). His expected vote, the journalist's rating before bonuses, takes
a fixture term:

- **Outfield players** get `0.3 × (P(win) − P(loss))` from the match's 1X2 (`FIXTURE_EFFECT`, §A4). The method expects the
  vote to move "only about ±0.15 with the result", and `product.md` gives the same figure as the owner's estimate,
  "to be measured".
- **Keepers** get their own formula (§A6). Their skill is their average with their goals conceded added back, and their
  expected vote then takes 0.35 for each goal the opponent is expected to score (`KEEPER_BETA`).
- **The simulation** already draws one score per match (§A7). Keepers' votes and every goal follow that score, but an
  outfield player's vote is drawn around its expected value with its own noise (`VOTE_NOISE`), whatever the score.

The owner asked on 2026-12-01 whether a defender's rating should depend on the goals his team concedes. Measured on the
two rounds whose calibration sets hold the league's ratings (rounds 12 and 13: 20 matches, 436 starters), it does, far
more than the method assumes. Rounds 10 and 11 were scored before the sets kept ratings.

| Role | Starts | Average rating: none conceded | 1 conceded | 2 conceded | 3 or more |
|---|---:|---:|---:|---:|---:|
| Defenders | 172 | 6.35 (68) | 6.00 (38) | 5.23 (15) | 5.05 (51) |
| Midfielders | 158 | 6.31 (67) | 6.15 (40) | 5.77 (15) | 5.60 (36) |
| Forwards | 66 | 6.62 (24) | 6.27 (11) | 5.88 (8) | 5.76 (23) |
| Keepers | 40 | 6.41 (16) | 6.39 (9) | 6.25 (4) | 5.91 (11) |

- **Defenders** average 6.38 after a win, 5.86 after a draw and 5.18 after a defeat: about ±0.6 with the result, not
  ±0.15. Fitted on goals conceded and goals scored together, a defender's rating moves −0.31 per goal conceded and +0.10
  per goal scored (± 0.02, one standard error). Within each defender's own matches it moves −0.35 per goal conceded.
- **Midfielders** move −0.12 per goal conceded and +0.24 per goal scored (± 0.03).
- **Forwards** move +0.42 per goal scored, but that includes their own goals, which the model already prices
  (`GOAL_VOTE_LIFT`).
- **Keepers**: 40 starts are too few to say. After the fact they move −0.11 to −0.18 per goal conceded. Before kickoff,
  against their own average, they move about −0.4 ± 0.16 per expected goal conceded beyond their club's usual. Both
  readings sit around the method's 0.35.

The term as built has three faults:

1. **It is too small.** Before kickoff, what the model's expected vote leaves unexplained without its fixture term grows
   with P(win) − P(loss) at +0.84 ± 0.11 for defenders, +0.55 ± 0.11 for midfielders and +0.89 ± 0.23 for forwards,
   against the 0.30 the model adds.
2. **It counts the team twice.** It is added on top of an average that already holds the team's usual results: a strong
   club's players gain from their usual wins twice, and a weak club's lose twice. Measured against each club's usual goals
   per match instead, a defender's rating moves −0.39 ± 0.09 per expected goal conceded beyond his club's usual, which
   agrees with the −0.31 to −0.35 per goal after the fact.
3. **The answer can't show it.** What would flip a comparison moves only the leader's own team's expected goals, with
   the vote held where it is. A defender's bonuses hang little on those goals, so for two defenders it seldom finds a
   flip, which reads as "the opponent doesn't matter".

For example, take two defenders in one round:

- **Defender A**'s club usually scores 1.5 and concedes 1.0 a match. This time it is expected to score 1.1 and concede 1.7.
- **Defender B**'s club usually scores 1.75 and concedes 2.0. This time it is expected to score 1.85 and concede 1.2.

Today's term puts 0.16 between them. The measured values, net of each club's usual, put 0.5 to 0.75 between them. That
is enough to turn a 0.20 lean for A into a lean for B.

The evidence is two rounds, and 11 of their 40 sides conceded three or more, nearly twice the usual share, so the values
may come out smaller on more rounds. Fantacalcio-Online's ratings page shows each match's final score and each player's
goals, beside the ratings Fantadamus already reads from it (ADR-0007). Reading it again for the rounds already played
gives about 2,800 starters, enough to fit every value under the existing 1,500 minimum.

As in `mvp-recalibrate` and `mvp-cameos`, the numbers change only through a proposal the owner approves. Until then,
every answer stays as it is.

## Glossary

| Term | Meaning |
|---|---|
| Expected vote | A player's expected rating before bonuses (method §A4) |
| Club's usual | His club's goals for and against per match this season, from the table |
| Match's expected goals | His team's and the opponent's expected goals in this match: the fit to the odds, or the regressed form that stands in for them (§A4) |
| Values per goal | How much a role's rating moves per goal conceded and per goal scored, beyond his own goals |
| Scoreline term | His values per goal times the match's expected goals, each measured from his club's usual |

## Requirements

### Requirement 1: The expected vote follows the expected score

**User Story:** As a player, I want a player's expected rating to reflect how his match is expected to go, measured against
how his club usually does, so that a fixture moves the call by what it is worth.

- **R1.1** WHEN the engine prices an outfield player's expected vote, THE SYSTEM SHALL take his season average net of his
  club's usual goals for and against at his role's values per goal. It SHALL shrink that toward the role's baseline with
  today's weight, n / (n + 10), and add the scoreline term from the match's expected goals.
- **R1.2** The scoreline term SHALL take the place of `FIXTURE_EFFECT` for a role whose values are set; a role whose
  values are 0 keeps `FIXTURE_EFFECT` (the owner's amendment, 2026-12-01). Nothing else in a player's value changes:
  his bonuses, his yellow cards, his cameo or the chances that he plays.
- **R1.3** Each role (P, D, C, A) SHALL have its own values per goal conceded and per goal scored. A player's value per
  goal scored SHALL leave out his own goals, which `GOAL_VOTE_LIFT` already prices.
- **R1.4** Keepers SHALL keep §A6's formula. `KEEPER_BETA` becomes their value per goal conceded, fitted and proposed
  with the others.
- **R1.5** The values per goal SHALL start at 0 and `FIXTURE_EFFECT` SHALL stay at 0.3, so that the slice changes no
  number until the owner approves values. A role whose values are approved drops `FIXTURE_EFFECT` in the same change;
  the others keep it at 0.3 (the owner's amendment, 2026-12-01).

### Requirement 2: The simulation's votes follow the drawn score

**User Story:** As a player, I want the chance of each threshold to reflect that a club's players rise and fall together, so
that a lineup built on one defence shows its real risk (decision 3).

- **R2.1** WHEN the simulation draws a match's score, THE SYSTEM SHALL move each starter's vote by his role's values
  times the goals his team conceded and scored in that draw, less what was expected. His expected vote is unchanged.
- **R2.2** Each outfield starter's own noise SHALL shrink by the score's share of his spread, so that his whole spread
  stays at `VOTE_NOISE`. A keeper's vote already follows the score and is unchanged.
- **R2.3** With the values at 0 the simulation SHALL draw exactly what it draws today.
- **R2.4** The time budgets of `mvp-store` SHALL hold at season size.

### Requirement 3: The values fitted from the ratings page, checked and approved

**User Story:** As the owner, I want the values fitted on enough rated matches, checked where they weren't fitted, and
changed only when I approve them.

- **R3.1** THE SYSTEM SHALL read each match's final score and each player's goals from Fantacalcio-Online's ratings page,
  beside the ratings it reads there now, and store them with them. ADR-0007's row for the page SHALL say so.
- **R3.2** THE SYSTEM SHALL read the ratings page again, once, for each round already played whose score it lacks, at
  the collector's pace, on the owner's go-ahead (decision 1).
- **R3.3** THE SYSTEM SHALL fit each role's values per goal from its starters' Fantacalcio.it ratings against their
  match's score. Each player is measured against his own matches, so that a club's strength isn't taken for the score's
  effect. Each value SHALL come with its sample and its 90% interval.
- **R3.4** Each value SHALL be checked where it wasn't fitted, one round held out at a time, as `mvp-recalibrate` R6
  checks every value. On the rounds with odds held before kickoff, the check SHALL compare the rating's error with
  today's `FIXTURE_EFFECT`, one role at a time (the owner's amendment, 2026-12-01). A value SHALL be proposed only with 1,500 rated players whose match's score is known
  (`MINIMUM_SAMPLE["ratings"]`), and only if it helps wherever it was held out.
- **R3.5** `fantadamus recalibrate` SHALL list the values with their evidence and checks, and change nothing. An approved
  set SHALL land as a pull request with its entry in the calibration log, between one round's last match and the next
  round's alert window, so that no alert comes from the values changing. The tests worked out by hand SHALL keep
  today's values (the `start_values` fixture).
- **R3.6** WHEN values are approved, THE SYSTEM SHALL show what they move on the last scored round's stored facts at its
  lock: the owner's lineup and the round's cards, with every answer's shape unchanged.

### Requirement 4: The answer shows it

**User Story:** As a player, I want to see how much the fixture moved a player, so that I can judge it.

- **R4.1** A comparison and an outlook SHALL show each player's scoreline term in points, with the match's expected goals
  and his club's usual that it comes from. The lineup's answer keeps its shape.
- **R4.2** What would flip a comparison of two outfield players SHALL move the match's expected goals with the vote
  following them, as a keeper comparison already does with the opponent's expected goals.
- **R4.3** A match card SHALL show the term once for each side, and stay within its 15 KB budget.
- **R4.4** The agent prompt SHALL not grow: it holds 12,911 of its 13,000 characters. The tools' output carries the new
  lines.

### Requirement 5: Proof and docs

- **R5.1** Each requirement SHALL come with its test written first. The slice SHALL need no new dependency, service or
  account, and read no page beyond R3.2's.
- **R5.2** Method §A4, §A6 and §A7, the calibration log, `answer-formats.md` and `engine/constants.py` SHALL say what the
  values mean. Once values are approved, `product.md`'s "about ±0.15 with his team's result" SHALL give the measured
  figure instead.
- **R5.3** On a copy of the owner's lake, with the values at 0, every answer SHALL be identical to today's.

The code lands after round 14 has been answered on the approved cameo share. Round 14 then shows that share alone, and
the values come at the earliest for round 15. Amended by the owner on 2026-12-01: the defenders' values land before
round 14's alert window (the amendment below).

## Acceptance tests

| Test | Proves | Requirement |
|---|---|---|
| AT-1 | The expected vote by hand: a defender net of his club's usual at two fixtures with the values set; with the values at 0 and `FIXTURE_EFFECT` at 0.3, today's number | R1.1, R1.2, R1.5 |
| AT-2 | Each role's values and a forward's own goals left out; a keeper's value per goal conceded as `KEEPER_BETA` | R1.3, R1.4 |
| AT-3 | The simulation: with the values at 0, today's draws; with the values set, each expected vote unchanged and each spread kept, one club's defenders moving together and the two sides moving apart; the budgets held | R2.1 to R2.4 |
| AT-4 | The ratings page read with its score and each player's goals, from synthetic pages; a page without a score still read; the contract's version bumped | R3.1 |
| AT-5 | The rounds already played read once each, politely, with a scripted fetcher | R3.2 |
| AT-6 | The fit by hand on invented ratings and scores: each value with its sample and interval, held out by round, not proposed below its minimum | R3.3, R3.4 |
| AT-7 | The proposal on the owner's stored facts, changing nothing; manual: the owner approves or turns down the values; an approved set's log entry and what it moves | R3.5, R3.6 |
| AT-8 | The answers: the term in a comparison's and an outlook's breakdown, the lineup's shape unchanged, the flip on the match's expected goals, a card within 15 KB, the prompt unchanged | R4.1 to R4.4 |
| AT-9 | The owner's lake answers identically with the values at 0; no new dependency; the docs updated | R5.1 to R5.3 |

## Review (Analyze-Requirements style)

- **Ambiguity:**
  - The club's usual is the table's goals per match.
  - The match's expected goals are the ones the bonuses already use.
  - A player who changed clubs mid-season has a season average that spans both clubs, measured against his current
    club's usual: a small error, left as it is.
- **Conflict:**
  - A forward's own goals already lift his vote. The fit takes them out, from the page's goals (R1.3, R3.1).
  - A keeper's malus per goal conceded is a league rule, apart from his vote. It is untouched.
- **Testability:** every requirement has a test. The only manual one is the owner's approval.
- **Dependencies:**
  - `mvp-recalibrate`: the proposal, the checks and the log.
  - `mvp-sources`: the ratings page's reader and ADR-0007.
  - `mvp-lineup`: the simulation.
  - `mvp-roles`: the keepers' formula and the comparison's flip.
- **Risk:** the evidence is two rounds with many heavy scores. That is why the values change only through the proposal,
  on the rounds read again (R3.2).

## Decisions for the owner

All three decided by the owner on 2026-12-01, as recommended ("Approve all three").

1. **Read the ratings pages of rounds 1 to 13 again, once, for each match's score and each player's goals?**
   - **Recommendation:** yes. It is 13 requests to an approved page, at one a second, and gives about 2,800 starters. The
     values can then be fitted now under today's 1,500 minimum, without changing it.
   - **Without it:** rounds are added only as they are played, at about 280 rated players a round, so the minimum is met
     around round 17.
2. **One formula for every role, each with its own values, in place of `FIXTURE_EFFECT`?**
   - **Recommendation:** yes. Defenders move most and midfielders about half as much. Forwards move little once their own
     goals are out, and the fit can say so with a value near 0. Keepers keep §A6 with `KEEPER_BETA` refitted.
   - **The alternative**, defenders only, would keep two mechanisms side by side, and every other role would go on
     counting its club twice.
3. **Have the simulation's votes follow the drawn score in this slice?**
   - **Recommendation:** yes. It changes no expected score. It does change the chance of each threshold when a lineup
     holds several players of one club, because they rise and fall together. It is a few lines in the simulation, with
     each player's own noise trimmed so that his spread stays at today's.
   - **The alternative** is to do it later; until then a lineup built on one defence shows its thresholds as if its
     players were independent.

### Amendment, 2026-12-01: defenders only, for round 14

Task 6.1's proposal, on rounds 1 to 13 (2,844 rated starters with their match's score), as the owner read it:

- **Defenders** pass every check: −0.310 per goal conceded (90%: 0.289 to 0.331) and +0.112 per goal scored (0.089 to
  0.136), better in 13 of 13 held-out rounds, and before kickoff better than today's term in rounds 12 and 13.
- **Midfielders** pass held out (0.178 each way) but gain nothing before kickoff; **forwards** fail held out (11 of 13),
  and before kickoff today's term beats them.
- **The set**, as the design had it (`FIXTURE_EFFECT` to 0 for everyone), fails before kickoff: better in round 12,
  worse in 13. **`KEEPER_BETA`**'s refit (0.133) fails its check (10 of 13), so it stays 0.35.

The owner chose (2026-12-01): **defenders only**, so that a role whose values are approved drops the fixture term and
the others keep it, each role checked before kickoff on its own (R1.2, R1.5, R3.4 above). And **now, for round 14**:
the values land before round 14's alert window (Thursday 3 December, 20:45 Rome), so round 14 is answered with both the
cameo share and the defenders' values, and the cameo share gets no round of its own.

On 4 December the values had missed that window: the session building them ended before their pull request. The
owner chose to land them anyway, on the morning of round 14's lock, and to ask for the lineup again so that the alerts
compare with it ("Now, for tonight"). R3.5's timing is waived for this one change.
